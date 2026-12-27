"""Pure-stdlib binary media header, EXIF privacy, and metadata stripper."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import math
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-exif-media-inspect"

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_PNG_COLOR_TYPES = {
    0: "grayscale",
    2: "rgb",
    3: "indexed",
    4: "grayscale_alpha",
    6: "rgba",
}
_PNG_PRIVACY_CHUNKS = {b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"}
_BMP_COMPRESSIONS = {0: "BI_RGB", 1: "BI_RLE8", 2: "BI_RLE4", 3: "BI_BITFIELDS", 6: "BI_ALPHABITFIELDS"}
_WAV_FORMATS = {1: "PCM", 3: "IEEE_FLOAT", 6: "ALAW", 7: "MULAW", 65534: "EXTENSIBLE"}

_EXIF_ASCII_TAGS = {
    0x010F: "make",
    0x0110: "model",
    0x0131: "software",
    0x0132: "datetime",
    0x013B: "artist",
    0x8298: "copyright",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_media",
        "description": "Inspect PNG, JPEG, GIF, BMP, WebP, or WAV header and metadata from path, base64_data, or hex_data.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "base64_data": {"type": "string"},
                "hex_data": {"type": "string"},
            },
        },
    },
    {
        "name": "check_privacy_risks",
        "description": "Assess privacy exposure (GPS, EXIF, XMP, IPTC, comments) for a media file or byte payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "base64_data": {"type": "string"},
                "hex_data": {"type": "string"},
            },
        },
    },
    {
        "name": "strip_metadata",
        "description": "Strip privacy-bearing metadata chunks/segments cleanly from PNG or JPEG payloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "base64_data": {"type": "string"},
                "hex_data": {"type": "string"},
                "strip_icc": {"type": "boolean"},
                "output_path": {"type": "string"},
            },
        },
    },
    {
        "name": "batch_inspect",
        "description": "Inspect multiple media items and return per-item reports plus summary counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
]


def _load_bytes(
    path: str | None = None,
    base64_data: str | None = None,
    hex_data: str | None = None,
) -> bytes:
    provided = sum(1 for v in (path, base64_data, hex_data) if v is not None)
    if provided != 1:
        raise ValueError("Provide exactly one of path, base64_data, or hex_data")
    if path is not None:
        fp = Path(path)
        if not fp.is_file():
            raise ValueError(f"File not found: {path}")
        return fp.read_bytes()
    if base64_data is not None:
        try:
            return base64.b64decode(base64_data.strip(), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"Invalid base64_data: {exc}") from exc
    cleaned = "".join(str(hex_data).split())
    try:
        return bytes.fromhex(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid hex_data: {exc}") from exc


def _aspect_ratio(width: int | None, height: int | None) -> str | None:
    if not width or not height or width <= 0 or height <= 0:
        return None
    g = math.gcd(width, height)
    return f"{width // g}:{height // g}"


def _base_report(fmt: str, mime: str, size: int) -> dict[str, Any]:
    return {
        "format": fmt,
        "mime_type": mime,
        "byte_size": size,
        "width": None,
        "height": None,
        "aspect_ratio": None,
        "bit_depth": None,
        "color_type": None,
        "has_exif": False,
        "has_gps_privacy_risk": False,
        "has_icc": False,
        "has_xmp": False,
        "has_iptc": False,
        "has_comments_or_text": False,
        "is_animated": False,
        "frame_count": 1,
        "privacy_flags": [],
        "details": {},
    }


def _finalize_report(rep: dict[str, Any]) -> dict[str, Any]:
    rep["aspect_ratio"] = _aspect_ratio(rep["width"], rep["height"])
    flags: list[str] = []
    if rep["has_gps_privacy_risk"]:
        flags.append("gps_ifd_present")
    if rep["has_exif"]:
        flags.append("exif_present")
    if rep["has_xmp"]:
        flags.append("xmp_present")
    if rep["has_iptc"]:
        flags.append("iptc_present")
    if rep["has_comments_or_text"]:
        flags.append("text_or_comment_present")
    if rep["has_icc"]:
        flags.append("icc_profile_present")
    rep["privacy_flags"] = flags
    return rep


def _parse_tiff_exif(exif_body: bytes) -> dict[str, Any]:
    info: dict[str, Any] = {"byte_order": None, "has_gps_ifd": False, "orientation": None, "tags": {}}
    if len(exif_body) < 8:
        return info
    order = exif_body[:2]
    if order == b"II":
        endian = "<"
        info["byte_order"] = "little"
    elif order == b"MM":
        endian = ">"
        info["byte_order"] = "big"
    else:
        return info
    magic, ifd_offset = struct.unpack_from(f"{endian}HI", exif_body, 2)
    if magic != 42 or ifd_offset + 2 > len(exif_body):
        return info
    count = struct.unpack_from(f"{endian}H", exif_body, ifd_offset)[0]
    pos = ifd_offset + 2
    for _ in range(min(count, 256)):
        if pos + 12 > len(exif_body):
            break
        tag, field_type, num_vals = struct.unpack_from(f"{endian}HHI", exif_body, pos)
        val_bytes = exif_body[pos + 8:pos + 12]
        if tag == 0x8825:
            info["has_gps_ifd"] = True
        elif tag == 0x0112 and field_type == 3 and num_vals >= 1:
            info["orientation"] = struct.unpack_from(f"{endian}H", val_bytes, 0)[0]
        elif tag in _EXIF_ASCII_TAGS and field_type == 2 and 0 < num_vals <= 256:
            if num_vals <= 4:
                raw_txt = val_bytes[:num_vals]
            else:
                off = struct.unpack_from(f"{endian}I", val_bytes, 0)[0]
                raw_txt = exif_body[off:off + num_vals] if off + num_vals <= len(exif_body) else b""
            decoded = raw_txt.split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()
            if decoded:
                info["tags"][_EXIF_ASCII_TAGS[tag]] = decoded
        pos += 12
    return info


def _parse_png(data: bytes) -> dict[str, Any]:
    rep = _base_report("png", "image/png", len(data))
    pos = 8
    chunks: list[str] = []
    bad_crc = 0
    fctl_count = 0
    text_keys: list[str] = []
    while pos + 8 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        ctype = data[pos + 4:pos + 8]
        start = pos + 8
        end = start + length
        crc_end = end + 4
        if crc_end > len(data):
            break
        payload = data[start:end]
        stored_crc = struct.unpack_from(">I", data, end)[0]
        calc_crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        if stored_crc != calc_crc:
            bad_crc += 1
        name = ctype.decode("ascii", errors="replace")
        chunks.append(name)
        if ctype == b"IHDR" and len(payload) >= 13:
            w, h, bdepth, ctype_code, comp, filt, inter = struct.unpack_from(">IIBBBBB", payload, 0)
            rep["width"] = w
            rep["height"] = h
            rep["bit_depth"] = bdepth
            rep["color_type"] = _PNG_COLOR_TYPES.get(ctype_code, f"unknown({ctype_code})")
            rep["details"]["compression"] = comp
            rep["details"]["filter"] = filt
            rep["details"]["interlaced"] = bool(inter)
        elif ctype == b"eXIf":
            rep["has_exif"] = True
            exif = _parse_tiff_exif(payload)
            rep["details"]["exif"] = exif
            if exif["has_gps_ifd"]:
                rep["has_gps_privacy_risk"] = True
        elif ctype == b"iCCP":
            rep["has_icc"] = True
        elif ctype in (b"tEXt", b"iTXt", b"zTXt"):
            rep["has_comments_or_text"] = True
            key = payload.split(b"\x00", 1)[0].decode("latin-1", errors="replace")
            if key:
                text_keys.append(key)
        elif ctype == b"pHYs" and len(payload) == 9:
            ppu_x, ppu_y, unit = struct.unpack_from(">IIB", payload, 0)
            if unit == 1:
                rep["details"]["dpi"] = [round(ppu_x * 0.0254, 1), round(ppu_y * 0.0254, 1)]
        elif ctype == b"acTL" and len(payload) >= 8:
            rep["is_animated"] = True
            rep["details"]["apng_declared_frames"] = struct.unpack_from(">I", payload, 0)[0]
        elif ctype == b"fcTL":
            fctl_count += 1
        elif ctype == b"tRNS":
            rep["details"]["has_transparency_chunk"] = True
        pos = crc_end
        if ctype == b"IEND":
            break
    if rep["is_animated"]:
        rep["frame_count"] = max(rep["details"].get("apng_declared_frames", 0), fctl_count, 1)
    rep["details"]["chunks"] = chunks
    rep["details"]["bad_crc_chunks"] = bad_crc
    if text_keys:
        rep["details"]["text_keys"] = text_keys
    return _finalize_report(rep)


def _parse_jpeg(data: bytes) -> dict[str, Any]:
    rep = _base_report("jpeg", "image/jpeg", len(data))
    pos = 2
    segments: list[str] = []
    comments: list[str] = []
    while pos + 1 < len(data):
        if data[pos] != 0xFF:
            pos += 1
            continue
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker in (0xD8, 0x00, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if marker == 0xD9:
            segments.append("EOI")
            break
        if marker == 0xDA:
            segments.append("SOS")
            break
        if pos + 2 > len(data):
            break
        seg_len = struct.unpack_from(">H", data, pos)[0]
        if seg_len < 2 or pos + seg_len > len(data):
            break
        payload = data[pos + 2:pos + seg_len]
        pos += seg_len
        if marker in (0xC0, 0xC1, 0xC2) and len(payload) >= 6:
            prec, h, w, comps = struct.unpack_from(">BHHB", payload, 0)
            rep["width"] = w
            rep["height"] = h
            rep["bit_depth"] = prec
            rep["color_type"] = {1: "grayscale", 3: "ycbcr", 4: "cmyk"}.get(comps, f"{comps}_channel")
            rep["details"]["progressive"] = marker == 0xC2
            segments.append(f"SOF{marker - 0xC0}")
        elif marker == 0xE0 and payload.startswith(b"JFIF\x00"):
            segments.append("APP0")
            if len(payload) >= 12:
                units, xd, yd = struct.unpack_from(">BHH", payload, 7)
                rep["details"]["jfif_density"] = {"units": units, "x": xd, "y": yd}
        elif marker == 0xE1:
            segments.append("APP1")
            if payload.startswith(b"Exif\x00\x00"):
                rep["has_exif"] = True
                exif = _parse_tiff_exif(payload[6:])
                rep["details"]["exif"] = exif
                if exif["has_gps_ifd"]:
                    rep["has_gps_privacy_risk"] = True
            elif payload.startswith(b"http://ns.adobe.com/xap/1.0/\x00"):
                rep["has_xmp"] = True
        elif marker == 0xE2 and payload.startswith(b"ICC_PROFILE\x00"):
            segments.append("APP2")
            rep["has_icc"] = True
        elif marker == 0xED:
            segments.append("APP13")
            rep["has_iptc"] = True
        elif marker == 0xFE:
            segments.append("COM")
            rep["has_comments_or_text"] = True
            comments.append(payload.decode("utf-8", errors="replace")[:120])
        elif 0xE0 <= marker <= 0xEF:
            segments.append(f"APP{marker - 0xE0}")
        else:
            segments.append(f"0xFF{marker:02X}")
    rep["details"]["segments"] = segments
    if comments:
        rep["details"]["comments"] = comments
    return _finalize_report(rep)


def _parse_gif(data: bytes) -> dict[str, Any]:
    rep = _base_report("gif", "image/gif", len(data))
    if len(data) < 13:
        raise ValueError("Truncated GIF header")
    version = data[:6].decode("ascii", errors="replace")
    w, h, packed, bg_idx, aspect = struct.unpack_from("<HHBBB", data, 6)
    rep["width"] = w
    rep["height"] = h
    rep["bit_depth"] = ((packed & 0x70) >> 4) + 1
    rep["color_type"] = "indexed"
    rep["details"]["version"] = version
    rep["details"]["background_index"] = bg_idx
    rep["details"]["pixel_aspect_byte"] = aspect
    pos = 13
    if packed & 0x80:
        gct_entries = 1 << ((packed & 0x07) + 1)
        rep["details"]["global_color_table_size"] = gct_entries
        pos += 3 * gct_entries
    frames = 0
    while pos < len(data):
        intro = data[pos]
        pos += 1
        if intro == 0x3B:
            break
        if intro == 0x2C:
            if pos + 9 > len(data):
                break
            img_packed = data[pos + 8]
            pos += 9
            frames += 1
            if img_packed & 0x80:
                pos += 3 * (1 << ((img_packed & 0x07) + 1))
            if pos >= len(data):
                break
            pos += 1  # LZW min code size
            while pos < len(data) and data[pos] != 0:
                pos += 1 + data[pos]
            pos += 1
        elif intro == 0x21:
            if pos >= len(data):
                break
            label = data[pos]
            pos += 1
            if label == 0xFE:
                rep["has_comments_or_text"] = True
            block_bytes = b""
            while pos < len(data) and data[pos] != 0:
                blen = data[pos]
                block_bytes += data[pos + 1:pos + 1 + blen]
                pos += 1 + blen
            pos += 1
            if label == 0xFF and block_bytes.startswith(b"NETSCAPE2.0") and len(block_bytes) >= 14:
                rep["details"]["loop_count"] = struct.unpack_from("<H", block_bytes, 12)[0]
        else:
            break
    rep["frame_count"] = max(1, frames)
    rep["is_animated"] = frames > 1
    return _finalize_report(rep)


def _parse_bmp(data: bytes) -> dict[str, Any]:
    rep = _base_report("bmp", "image/bmp", len(data))
    if len(data) < 26:
        raise ValueError("Truncated BMP header")
    file_size, _, _, offset, dib_size = struct.unpack_from("<IHHII", data, 2)
    rep["details"]["declared_file_size"] = file_size
    rep["details"]["pixel_offset"] = offset
    rep["details"]["dib_header_size"] = dib_size
    if dib_size == 12 and len(data) >= 26:
        w, h, planes, bpp = struct.unpack_from("<HHHH", data, 18)
        rep["width"], rep["height"], rep["bit_depth"] = w, h, bpp
        rep["details"]["planes"] = planes
    elif dib_size >= 40 and len(data) >= 54:
        w, h_raw, planes, bpp, comp, _, xppm, yppm, used, _ = struct.unpack_from("<iiHHIIIIII", data, 18)
        rep["width"], rep["height"], rep["bit_depth"] = w, abs(h_raw), bpp
        rep["details"]["top_down"] = h_raw < 0
        rep["details"]["planes"] = planes
        rep["details"]["compression"] = _BMP_COMPRESSIONS.get(comp, f"unknown({comp})")
        rep["details"]["colors_used"] = used
        if xppm > 0 and yppm > 0:
            rep["details"]["dpi"] = [round(xppm * 0.0254, 1), round(yppm * 0.0254, 1)]
    rep["color_type"] = "indexed" if (rep["bit_depth"] or 0) <= 8 else "rgb"
    return _finalize_report(rep)


def _parse_webp(data: bytes) -> dict[str, Any]:
    rep = _base_report("webp", "image/webp", len(data))
    pos = 12
    chunks: list[str] = []
    anmf = 0
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        clen = struct.unpack_from("<I", data, pos + 4)[0]
        payload = data[pos + 8:pos + 8 + clen]
        chunks.append(cid.decode("ascii", errors="replace"))
        if cid == b"VP8X" and len(payload) >= 10:
            flags = payload[0]
            rep["has_icc"] = bool(flags & 0x20)
            rep["is_animated"] = bool(flags & 0x02)
            rep["has_exif"] = bool(flags & 0x08)
            rep["has_xmp"] = bool(flags & 0x04)
            rep["details"]["has_alpha"] = bool(flags & 0x10)
            rep["width"] = int.from_bytes(payload[4:7], "little") + 1
            rep["height"] = int.from_bytes(payload[7:10], "little") + 1
        elif cid == b"VP8 " and len(payload) >= 10 and rep["width"] is None:
            w_raw, h_raw = struct.unpack_from("<HH", payload, 6)
            rep["width"] = w_raw & 0x3FFF
            rep["height"] = h_raw & 0x3FFF
            rep["details"]["codec"] = "lossy_vp8"
        elif cid == b"VP8L" and len(payload) >= 5 and rep["width"] is None:
            bits = struct.unpack_from("<I", payload, 1)[0]
            rep["width"] = (bits & 0x3FFF) + 1
            rep["height"] = ((bits >> 14) & 0x3FFF) + 1
            rep["details"]["codec"] = "lossless_vp8l"
        elif cid == b"EXIF":
            rep["has_exif"] = True
            exif = _parse_tiff_exif(payload[6:] if payload.startswith(b"Exif\x00\x00") else payload)
            rep["details"]["exif"] = exif
            if exif["has_gps_ifd"]:
                rep["has_gps_privacy_risk"] = True
        elif cid == b"XMP ":
            rep["has_xmp"] = True
        elif cid == b"ICCP":
            rep["has_icc"] = True
        elif cid == b"ANMF":
            anmf += 1
        pos += 8 + clen + (clen & 1)
    if anmf > 0:
        rep["is_animated"] = True
        rep["frame_count"] = anmf
    rep["details"]["chunks"] = chunks
    return _finalize_report(rep)


def _parse_wav(data: bytes) -> dict[str, Any]:
    rep = _base_report("wav", "audio/wav", len(data))
    pos = 12
    chunks: list[str] = []
    byte_rate = 0
    data_size = 0
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        clen = struct.unpack_from("<I", data, pos + 4)[0]
        payload = data[pos + 8:pos + 8 + clen]
        chunks.append(cid.decode("ascii", errors="replace"))
        if cid == b"fmt " and len(payload) >= 16:
            afmt, channels, srate, brate, balign, bps = struct.unpack_from("<HHIIHH", payload, 0)
            byte_rate = brate
            rep["bit_depth"] = bps
            rep["details"]["audio_format"] = _WAV_FORMATS.get(afmt, f"code_{afmt}")
            rep["details"]["channels"] = channels
            rep["details"]["sample_rate"] = srate
            rep["details"]["byte_rate"] = brate
            rep["details"]["block_align"] = balign
        elif cid == b"data":
            data_size = clen
            rep["details"]["data_bytes"] = clen
        elif cid == b"LIST" and payload.startswith(b"INFO"):
            rep["has_comments_or_text"] = True
        elif cid == b"bext":
            rep["has_comments_or_text"] = True
            rep["details"]["has_broadcast_ext"] = True
        pos += 8 + clen + (clen & 1)
    if byte_rate > 0 and data_size > 0:
        rep["details"]["duration_seconds"] = round(data_size / byte_rate, 3)
    rep["details"]["chunks"] = chunks
    return _finalize_report(rep)


def _inspect_bytes(data: bytes) -> dict[str, Any]:
    if data.startswith(_PNG_SIG):
        return _parse_png(data)
    if data.startswith(b"\xFF\xD8"):
        return _parse_jpeg(data)
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return _parse_gif(data)
    if data.startswith(b"BM"):
        return _parse_bmp(data)
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _parse_webp(data)
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return _parse_wav(data)
    raise ValueError("Unsupported or unrecognized media header")


def _strip_png(data: bytes, strip_icc: bool) -> tuple[bytes, list[str]]:
    drop = set(_PNG_PRIVACY_CHUNKS)
    if strip_icc:
        drop.add(b"iCCP")
    out = bytearray(_PNG_SIG)
    removed: list[str] = []
    pos = 8
    while pos + 8 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        ctype = data[pos + 4:pos + 8]
        end = pos + 12 + length
        if end > len(data):
            raise ValueError("Truncated PNG chunk during stripping")
        if ctype in drop:
            removed.append(ctype.decode("ascii", errors="replace"))
        else:
            out.extend(data[pos:end])
        pos = end
        if ctype == b"IEND":
            break
    return bytes(out), removed


def _strip_jpeg(data: bytes, strip_icc: bool) -> tuple[bytes, list[str]]:
    out = bytearray(b"\xFF\xD8")
    removed: list[str] = []
    pos = 2
    while pos + 1 < len(data):
        if data[pos] != 0xFF:
            out.extend(data[pos:])
            break
        start_marker = pos
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker == 0xDA:
            out.extend(data[start_marker:])
            break
        if marker == 0xD9:
            out.extend(b"\xFF\xD9")
            break
        if marker in (0x00, 0x01) or 0xD0 <= marker <= 0xD7:
            out.extend(data[start_marker:pos])
            continue
        if pos + 2 > len(data):
            raise ValueError("Truncated JPEG segment during stripping")
        seg_len = struct.unpack_from(">H", data, pos)[0]
        seg_end = pos + seg_len
        if seg_len < 2 or seg_end > len(data):
            raise ValueError("Invalid JPEG segment length")
        payload = data[pos + 2:seg_end]
        is_icc = marker == 0xE2 and payload.startswith(b"ICC_PROFILE\x00")
        if marker == 0xFE or (0xE1 <= marker <= 0xEF and (strip_icc or not is_icc)):
            removed.append("COM" if marker == 0xFE else f"APP{marker - 0xE0}")
        else:
            out.extend(data[start_marker:seg_end])
        pos = seg_end
    return bytes(out), removed


def inspect_media(path: str | None = None, base64_data: str | None = None, hex_data: str | None = None) -> dict[str, Any]:
    """Inspect binary header and metadata for a single media payload."""
    return _inspect_bytes(_load_bytes(path, base64_data, hex_data))


def check_privacy_risks(path: str | None = None, base64_data: str | None = None, hex_data: str | None = None) -> dict[str, Any]:
    """Produce a privacy risk assessment and stripping guidance."""
    info = _inspect_bytes(_load_bytes(path, base64_data, hex_data))
    findings: list[str] = []
    if info["has_gps_privacy_risk"]:
        findings.append("GPS IFD pointer (0x8825) detected inside EXIF metadata")
    if info["has_exif"]:
        findings.append("EXIF metadata present (may contain camera model, software, or timestamps)")
    if info["has_xmp"]:
        findings.append("XMP metadata present (may include editing history or author tags)")
    if info["has_iptc"]:
        findings.append("IPTC/Photoshop metadata present (may include creator or location info)")
    if info["has_comments_or_text"]:
        findings.append("Embedded text, comment, or INFO metadata chunk detected")
    if info["has_gps_privacy_risk"]:
        level = "high"
    elif info["has_exif"] or info["has_iptc"]:
        level = "medium"
    elif info["has_xmp"] or info["has_comments_or_text"]:
        level = "low"
    else:
        level = "none"
    can_strip = info["format"] in ("png", "jpeg")
    recs = (
        ["Run strip_metadata before sharing publicly."] if (findings and can_strip)
        else ["Re-export without metadata using an offline converter."] if findings
        else ["No high-risk privacy metadata detected."]
    )
    return {
        "format": info["format"],
        "risk_level": level,
        "findings": findings,
        "privacy_flags": info["privacy_flags"],
        "can_strip_in_place": can_strip,
        "recommendations": recs,
    }


def strip_metadata(
    path: str | None = None,
    base64_data: str | None = None,
    hex_data: str | None = None,
    strip_icc: bool = False,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Cleanly strip metadata chunks/segments from PNG or JPEG payloads."""
    raw = _load_bytes(path, base64_data, hex_data)
    if raw.startswith(_PNG_SIG):
        fmt = "png"
        cleaned, removed = _strip_png(raw, strip_icc)
    elif raw.startswith(b"\xFF\xD8"):
        fmt = "jpeg"
        cleaned, removed = _strip_jpeg(raw, strip_icc)
    else:
        raise ValueError("strip_metadata currently supports PNG and JPEG payloads only")
    if output_path:
        Path(output_path).write_bytes(cleaned)
    after = _inspect_bytes(cleaned)
    return {
        "format": fmt,
        "original_size": len(raw),
        "cleaned_size": len(cleaned),
        "bytes_removed": len(raw) - len(cleaned),
        "removed_items": removed,
        "remaining_privacy_flags": after["privacy_flags"],
        "cleaned_base64": base64.b64encode(cleaned).decode("ascii"),
        "output_path": output_path,
    }


def batch_inspect(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Inspect multiple media payloads and summarize results."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    results: list[dict[str, Any]] = []
    by_format: dict[str, int] = {}
    gps_count = 0
    animated_count = 0
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            results.append({"index": idx, "ok": False, "error": "item must be an object"})
            continue
        label = str(item.get("label") or f"item_{idx}")
        try:
            rep = inspect_media(item.get("path"), item.get("base64_data"), item.get("hex_data"))
            fmt = rep["format"]
            by_format[fmt] = by_format.get(fmt, 0) + 1
            if rep["has_gps_privacy_risk"]:
                gps_count += 1
            if rep["is_animated"]:
                animated_count += 1
            results.append({"label": label, "ok": True, "report": rep})
        except ValueError as exc:
            results.append({"label": label, "ok": False, "error": str(exc)})
    return {
        "total": len(items),
        "by_format": by_format,
        "gps_risk_count": gps_count,
        "animated_count": animated_count,
        "items": results,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "inspect_media":
            res = inspect_media(payload.get("path"), payload.get("base64_data"), payload.get("hex_data"))
        elif name == "check_privacy_risks":
            res = check_privacy_risks(payload.get("path"), payload.get("base64_data"), payload.get("hex_data"))
        elif name == "strip_metadata":
            res = strip_metadata(
                payload.get("path"),
                payload.get("base64_data"),
                payload.get("hex_data"),
                strip_icc=bool(payload.get("strip_icc", False)),
                output_path=payload.get("output_path"),
            )
        elif name == "batch_inspect":
            res = batch_inspect(payload["items"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline media header and EXIF inspector")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
