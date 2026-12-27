"""Audio Meta Inspector — pure-Python audio container header parser & QC auditor.

Supports WAV (RIFF), FLAC (STREAMINFO), MP3 (ID3v2 + MPEG frame sync), and Ogg (Vorbis/Opus).
Pure Python 3.12 stdlib only. Zero external binaries.
"""

from __future__ import annotations

import argparse
import base64
from collections import Counter
import json
from pathlib import Path
import struct
import sys
from typing import Any

PLUGIN_ID = "superai-audio-meta-inspector"
MAX_HEADER_READ = 262_144

MPEG_V1_L3_BITRATES = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
MPEG_V2_L3_BITRATES = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)
MPEG_SAMPLE_RATES = {
    3: (44100, 48000, 32000),  # MPEG1
    2: (22050, 24000, 16000),  # MPEG2
    0: (11025, 12000, 8000),   # MPEG2.5
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_audio_bytes",
        "description": "Parse audio container headers from base64-encoded bytes (WAV, FLAC, MP3/ID3v2, Ogg) and return normalized metadata and QC warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data_base64": {"type": "string", "description": "Base64-encoded audio bytes or header prefix."},
                "total_size_bytes": {"type": "integer", "description": "Optional full file size for duration estimation."},
                "filename": {"type": "string", "description": "Optional filename hint."},
            },
            "required": ["data_base64"],
        },
    },
    {
        "name": "inspect_audio_file",
        "description": "Inspect a local audio file header (bounded prefix read) for format, sample rate, channels, duration, tags, and QC warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "batch_inspect_audio",
        "description": "Inspect a list of local audio files and return per-file results plus format distribution and QC warning totals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["file_paths"],
        },
    },
]


def _synchsafe_to_int(raw4: bytes) -> int:
    return ((raw4[0] & 0x7F) << 21) | ((raw4[1] & 0x7F) << 14) | ((raw4[2] & 0x7F) << 7) | (raw4[3] & 0x7F)


def _decode_id3_text(payload: bytes) -> str:
    if not payload:
        return ""
    enc = payload[0]
    body = payload[1:]
    try:
        if enc == 0:
            return body.decode("latin-1", errors="replace").strip("\x00 ")
        if enc == 1:
            return body.decode("utf-16", errors="replace").strip("\x00 ")
        if enc == 2:
            return body.decode("utf-16-be", errors="replace").strip("\x00 ")
        return body.decode("utf-8", errors="replace").strip("\x00 ")
    except UnicodeDecodeError:
        return ""


def _parse_wav(data: bytes, total_size: int) -> dict[str, Any]:
    warnings: list[str] = []
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return {"format": "wav", "valid": False, "qc_warnings": ["Invalid RIFF/WAVE header"]}
    pos = 12
    fmt_info: dict[str, Any] = {}
    data_size = 0
    tags: dict[str, str] = {}
    while pos + 8 <= len(data):
        chunk_id = data[pos : pos + 4]
        chunk_size = struct.unpack_from("<I", data, pos + 4)[0]
        body_start = pos + 8
        body_end = body_start + chunk_size
        if chunk_id == b"fmt " and body_start + 16 <= len(data):
            audio_fmt, channels, sample_rate, byte_rate, block_align, bits = struct.unpack_from(
                "<HHIIHH", data, body_start
            )
            fmt_info = {
                "audio_format_code": audio_fmt,
                "codec": "PCM" if audio_fmt == 1 else ("IEEE_FLOAT" if audio_fmt == 3 else f"CODE_{audio_fmt}"),
                "channels": channels,
                "sample_rate": sample_rate,
                "byte_rate": byte_rate,
                "block_align": block_align,
                "bit_depth": bits,
            }
            if audio_fmt not in (1, 3):
                warnings.append(f"Non-PCM WAV codec code: {audio_fmt}")
        elif chunk_id == b"data":
            data_size = chunk_size
        elif chunk_id == b"LIST" and body_start + 4 <= len(data) and data[body_start : body_start + 4] == b"INFO":
            lp = body_start + 4
            limit = min(len(data), body_end)
            while lp + 8 <= limit:
                tid = data[lp : lp + 4].decode("ascii", errors="ignore")
                tsz = struct.unpack_from("<I", data, lp + 4)[0]
                tval = data[lp + 8 : min(limit, lp + 8 + tsz)].rstrip(b"\x00").decode("utf-8", errors="replace")
                if tid:
                    tags[tid] = tval
                lp += 8 + tsz + (tsz & 1)
        pos = body_end + (chunk_size & 1)
        if chunk_id == b"data" and body_end > len(data):
            break

    if not fmt_info:
        warnings.append("Missing WAV fmt chunk")
    if data_size == 0:
        warnings.append("WAV data chunk is empty or missing")
    byte_rate = int(fmt_info.get("byte_rate") or 0)
    duration_s = round(data_size / byte_rate, 3) if byte_rate > 0 and data_size > 0 else None
    riff_size = struct.unpack_from("<I", data, 4)[0] + 8
    if total_size > 0 and riff_size > total_size:
        warnings.append("RIFF chunk size exceeds total file size (possible truncation)")
    return {
        "format": "wav",
        "valid": bool(fmt_info),
        "container": "RIFF/WAVE",
        "codec": fmt_info.get("codec"),
        "sample_rate": fmt_info.get("sample_rate"),
        "channels": fmt_info.get("channels"),
        "bit_depth": fmt_info.get("bit_depth"),
        "bitrate_kbps": round((byte_rate * 8) / 1000.0, 1) if byte_rate else None,
        "duration_s": duration_s,
        "tags": tags,
        "qc_warnings": warnings,
    }


def _parse_flac(data: bytes, total_size: int) -> dict[str, Any]:
    warnings: list[str] = []
    if len(data) < 42 or data[:4] != b"fLaC":
        return {"format": "flac", "valid": False, "qc_warnings": ["Truncated FLAC header"]}
    pos = 4
    meta: dict[str, Any] = {}
    tags: dict[str, str] = {}
    while pos + 4 <= len(data):
        header_byte = data[pos]
        is_last = bool(header_byte & 0x80)
        block_type = header_byte & 0x7F
        length = int.from_bytes(data[pos + 1 : pos + 4], "big")
        start = pos + 4
        end = start + length
        if block_type == 0 and length >= 34 and end <= len(data):
            b = data[start : start + 34]
            sr_ch_bps_ts = int.from_bytes(b[10:18], "big")
            sample_rate = (sr_ch_bps_ts >> 44) & 0xFFFFF
            channels = ((sr_ch_bps_ts >> 41) & 0x7) + 1
            bit_depth = ((sr_ch_bps_ts >> 36) & 0x1F) + 1
            total_samples = sr_ch_bps_ts & 0xFFFFFFFFF
            duration_s = round(total_samples / sample_rate, 3) if sample_rate > 0 and total_samples > 0 else None
            bitrate = round((total_size * 8) / duration_s / 1000.0, 1) if duration_s and total_size > 0 else None
            meta = {
                "sample_rate": sample_rate,
                "channels": channels,
                "bit_depth": bit_depth,
                "total_samples": total_samples,
                "duration_s": duration_s,
                "bitrate_kbps": bitrate,
            }
        elif block_type == 4 and end <= len(data):
            vp = start
            vlen = struct.unpack_from("<I", data, vp)[0]
            vp += 4 + vlen
            if vp + 4 <= end:
                count = struct.unpack_from("<I", data, vp)[0]
                vp += 4
                for _ in range(min(count, 64)):
                    if vp + 4 > end:
                        break
                    clen = struct.unpack_from("<I", data, vp)[0]
                    vp += 4
                    if vp + clen > end:
                        break
                    entry = data[vp : vp + clen].decode("utf-8", errors="replace")
                    vp += clen
                    if "=" in entry:
                        k, v = entry.split("=", 1)
                        tags[k.upper()] = v
        pos = end
        if is_last:
            break
    if not meta:
        warnings.append("Missing FLAC STREAMINFO metadata block")
    elif meta.get("duration_s") is None:
        warnings.append("FLAC STREAMINFO total_samples is zero (duration unknown)")
    return {
        "format": "flac",
        "valid": bool(meta),
        "container": "FLAC",
        "codec": "FLAC",
        "sample_rate": meta.get("sample_rate"),
        "channels": meta.get("channels"),
        "bit_depth": meta.get("bit_depth"),
        "bitrate_kbps": meta.get("bitrate_kbps"),
        "duration_s": meta.get("duration_s"),
        "tags": tags,
        "qc_warnings": warnings,
    }


def _parse_id3v2(data: bytes) -> tuple[int, dict[str, str], list[str]]:
    if len(data) < 10 or data[:3] != b"ID3":
        return 0, {}, []
    ver_major = data[3]
    size = _synchsafe_to_int(data[6:10])
    total_tag_len = 10 + size
    warnings: list[str] = []
    tags: dict[str, str] = {"ID3V2_VERSION": f"2.{ver_major}.{data[4]}"}
    if size > 131_072:
        warnings.append(f"Large ID3v2 header ({size} bytes)")
    pos = 10
    limit = min(len(data), total_tag_len)
    if ver_major in (3, 4):
        while pos + 10 <= limit:
            fid = data[pos : pos + 4]
            if fid == b"\x00\x00\x00\x00":
                break
            fsz = _synchsafe_to_int(data[pos + 4 : pos + 8]) if ver_major == 4 else struct.unpack_from(">I", data, pos + 4)[0]
            if fsz <= 0 or pos + 10 + fsz > limit:
                break
            if fid.startswith(b"T") and fid != b"TXXX":
                key = fid.decode("ascii", errors="ignore")
                tags[key] = _decode_id3_text(data[pos + 10 : pos + 10 + fsz])
            pos += 10 + fsz
    return total_tag_len, tags, warnings


def _parse_mp3(data: bytes, total_size: int) -> dict[str, Any]:
    offset, tags, warnings = _parse_id3v2(data)
    audio_bytes = max(0, total_size - offset) if total_size > 0 else max(0, len(data) - offset)
    search_start = min(offset, len(data))
    frame_info: dict[str, Any] = {}
    for pos in range(search_start, max(search_start, len(data) - 4)):
        if data[pos] == 0xFF and (data[pos + 1] & 0xE0) == 0xE0:
            hdr = struct.unpack_from(">I", data, pos)[0]
            ver_bits = (hdr >> 19) & 0x3
            layer_bits = (hdr >> 17) & 0x3
            br_idx = (hdr >> 12) & 0xF
            sr_idx = (hdr >> 10) & 0x3
            ch_mode = (hdr >> 6) & 0x3
            if ver_bits == 1 or layer_bits == 0 or br_idx in (0, 15) or sr_idx == 3:
                continue
            sr_table = MPEG_SAMPLE_RATES.get(ver_bits)
            if not sr_table:
                continue
            sample_rate = sr_table[sr_idx]
            bitrate = MPEG_V1_L3_BITRATES[br_idx] if ver_bits == 3 else MPEG_V2_L3_BITRATES[br_idx]
            channels = 1 if ch_mode == 3 else 2
            duration_s = round((audio_bytes * 8) / (bitrate * 1000.0), 3) if bitrate > 0 and audio_bytes > 0 else None
            layer_map = {3: "Layer I", 2: "Layer II", 1: "Layer III"}
            frame_info = {
                "codec": f"MPEG {layer_map.get(layer_bits, 'Audio')}",
                "sample_rate": sample_rate,
                "channels": channels,
                "bitrate_kbps": float(bitrate),
                "duration_s": duration_s,
            }
            break
    if not frame_info:
        warnings.append("No valid MPEG audio frame sync header found in prefix")
    return {
        "format": "mp3",
        "valid": bool(frame_info),
        "container": "MP3",
        "codec": frame_info.get("codec"),
        "sample_rate": frame_info.get("sample_rate"),
        "channels": frame_info.get("channels"),
        "bit_depth": None,
        "bitrate_kbps": frame_info.get("bitrate_kbps"),
        "duration_s": frame_info.get("duration_s"),
        "tags": tags,
        "qc_warnings": warnings,
    }


def _parse_ogg(data: bytes) -> dict[str, Any]:
    warnings: list[str] = []
    if len(data) < 28 or data[:4] != b"OggS":
        return {"format": "ogg", "valid": False, "qc_warnings": ["Truncated Ogg page header"]}
    version = data[4]
    seg_count = data[26]
    if 27 + seg_count > len(data):
        return {"format": "ogg", "valid": False, "qc_warnings": ["Incomplete Ogg segment table"]}
    serial = struct.unpack_from("<I", data, 14)[0]
    body_start = 27 + seg_count
    payload = data[body_start:]
    codec = "Ogg"
    sample_rate = None
    channels = None
    bitrate_kbps = None
    if payload.startswith(b"\x01vorbis") and len(payload) >= 28:
        codec = "Vorbis"
        channels = payload[11]
        sample_rate = struct.unpack_from("<I", payload, 12)[0]
        br_nom = struct.unpack_from("<i", payload, 20)[0]
        if br_nom > 0:
            bitrate_kbps = round(br_nom / 1000.0, 1)
    elif payload.startswith(b"OpusHead") and len(payload) >= 19:
        codec = "Opus"
        channels = payload[9]
        sample_rate = 48000
    else:
        warnings.append("Unrecognized Ogg logical stream identification header")
    if version != 0:
        warnings.append(f"Unexpected Ogg stream version: {version}")
    warnings.append("Ogg duration requires tail-page granule scan")
    return {
        "format": "ogg",
        "valid": True,
        "container": f"Ogg (serial={serial})",
        "codec": codec,
        "sample_rate": sample_rate,
        "channels": channels,
        "bit_depth": None,
        "bitrate_kbps": bitrate_kbps,
        "duration_s": None,
        "tags": {},
        "qc_warnings": warnings,
    }


def _apply_common_qc(meta: dict[str, Any]) -> dict[str, Any]:
    warnings = list(meta.get("qc_warnings", []))
    sr = meta.get("sample_rate")
    ch = meta.get("channels")
    if isinstance(sr, int) and sr < 16000:
        warnings.append(f"Low sample rate ({sr} Hz < 16000 Hz)")
    if isinstance(ch, int) and ch not in (1, 2):
        warnings.append(f"Non-standard channel count ({ch})")
    meta["qc_warnings"] = warnings
    meta["qc_ok"] = meta.get("valid", False) and not any(
        w.startswith(("Missing", "Invalid", "Truncated", "No valid")) for w in warnings
    )
    return meta


def inspect_audio_bytes(
    data_base64: str,
    total_size_bytes: int | None = None,
    filename: str = "",
) -> dict[str, Any]:
    raw = base64.b64decode(data_base64, validate=True)
    if not raw:
        raise ValueError("Audio payload is empty")
    total_size = int(total_size_bytes) if total_size_bytes is not None else len(raw)

    if raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
        meta = _parse_wav(raw, total_size)
    elif raw[:4] == b"fLaC":
        meta = _parse_flac(raw, total_size)
    elif raw[:4] == b"OggS":
        meta = _parse_ogg(raw)
    elif raw[:3] == b"ID3" or (len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0):
        meta = _parse_mp3(raw, total_size)
    else:
        meta = {
            "format": "unknown",
            "valid": False,
            "container": "unknown",
            "codec": None,
            "sample_rate": None,
            "channels": None,
            "bit_depth": None,
            "bitrate_kbps": None,
            "duration_s": None,
            "tags": {},
            "qc_warnings": ["Unrecognized audio container signature"],
        }

    meta["file_size_bytes"] = total_size
    if filename:
        meta["filename"] = Path(filename).name
    return _apply_common_qc(meta)


def inspect_audio_file(file_path: str) -> dict[str, Any]:
    path = Path(str(file_path).strip())
    if not str(file_path).strip():
        raise ValueError("file_path must be a non-empty string")
    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path.name}")
    total_size = path.stat().st_size
    with path.open("rb") as fh:
        prefix = fh.read(MAX_HEADER_READ)
    b64 = base64.b64encode(prefix).decode("ascii")
    return inspect_audio_bytes(b64, total_size_bytes=total_size, filename=path.name)


def batch_inspect_audio(file_paths: list[str]) -> dict[str, Any]:
    if not isinstance(file_paths, list):
        raise ValueError("file_paths must be a list of paths")
    results: list[dict[str, Any]] = []
    formats: Counter[str] = Counter()
    total_duration = 0.0
    warning_count = 0
    for fp in file_paths:
        try:
            item = inspect_audio_file(str(fp))
        except (OSError, ValueError, FileNotFoundError) as exc:
            item = {"filename": Path(str(fp)).name, "format": "error", "valid": False, "qc_ok": False, "qc_warnings": [str(exc)]}
        formats[str(item.get("format", "unknown"))] += 1
        if isinstance(item.get("duration_s"), (int, float)):
            total_duration += float(item["duration_s"])
        warning_count += len(item.get("qc_warnings", []))
        results.append(item)
    return {
        "file_count": len(results),
        "format_counts": dict(formats),
        "total_duration_s": round(total_duration, 3),
        "total_qc_warnings": warning_count,
        "items": results,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "inspect_audio_bytes":
            return {
                "ok": True,
                "result": inspect_audio_bytes(
                    data_base64=str(args.get("data_base64", "")),
                    total_size_bytes=int(args["total_size_bytes"]) if args.get("total_size_bytes") is not None else None,
                    filename=str(args.get("filename", "")),
                ),
            }
        if tool_name == "inspect_audio_file":
            return {"ok": True, "result": inspect_audio_file(str(args.get("file_path", "")))}
        if tool_name == "batch_inspect_audio":
            return {"ok": True, "result": batch_inspect_audio(list(args.get("file_paths", [])))}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, FileNotFoundError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audio Meta Inspector CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}))
        return 1
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
