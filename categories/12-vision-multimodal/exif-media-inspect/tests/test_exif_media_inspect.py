"""Tests for exif-media-inspect plugin using programmatic binary fixtures."""

from __future__ import annotations

import base64
import json
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import exif_media_inspect as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def _png_chunk(ctype: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)


def _make_png(with_meta: bool = True, animated: bool = False) -> bytes:
    ihdr = struct.pack(">IIBBBBB", 64, 32, 8, 6, 0, 0, 0)
    parts = [b"\x89PNG\r\n\x1a\n", _png_chunk(b"IHDR", ihdr)]
    if animated:
        parts.append(_png_chunk(b"acTL", struct.pack(">II", 3, 0)))
        parts.append(_png_chunk(b"fcTL", b"\x00" * 26))
        parts.append(_png_chunk(b"fcTL", b"\x00" * 26))
    if with_meta:
        parts.append(_png_chunk(b"tEXt", b"Author\x00SuperAI"))
        parts.append(_png_chunk(b"iCCP", b"sRGB\x00\x00\x78\x9c"))
        parts.append(_png_chunk(b"pHYs", struct.pack(">IIB", 2835, 2835, 1)))
    parts.append(_png_chunk(b"IDAT", zlib.compress(b"\x00" * 16)))
    parts.append(_png_chunk(b"IEND", b""))
    return b"".join(parts)


def _make_jpeg_with_gps() -> bytes:
    # TIFF little-endian header + 3 IFD entries: Make (ASCII), Orientation (SHORT), GPS IFD pointer (0x8825)
    tiff = bytearray(b"II" + struct.pack("<HI", 42, 8))
    tiff += struct.pack("<H", 3)
    tiff += struct.pack("<HHI4s", 0x010F, 2, 4, b"Cam\x00")
    tiff += struct.pack("<HHIHH", 0x0112, 3, 1, 6, 0)
    tiff += struct.pack("<HHII", 0x8825, 4, 1, 64)
    app1_payload = b"Exif\x00\x00" + bytes(tiff)
    app1 = b"\xFF\xE1" + struct.pack(">H", len(app1_payload) + 2) + app1_payload
    com_payload = b"private comment"
    com = b"\xFF\xFE" + struct.pack(">H", len(com_payload) + 2) + com_payload
    app2_payload = b"ICC_PROFILE\x00\x01\x01data"
    app2 = b"\xFF\xE2" + struct.pack(">H", len(app2_payload) + 2) + app2_payload
    sof0_payload = struct.pack(">BHHB", 8, 480, 640, 3) + b"\x01\x11\x00\x02\x11\x00\x03\x11\x00"
    sof0 = b"\xFF\xC0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    sos = bytes([0xFF, 0xDA, 0x00, 0x04, 0x01, 0x00, 0x11, 0x22, 0xFF, 0xD9])
    return b"\xFF\xD8" + app1 + app2 + com + sof0 + sos


def _make_gif_animated() -> bytes:
    header = b"GIF89a" + struct.pack("<HHBBB", 16, 16, 0x90, 0, 0)
    gct = b"\x00\x00\x00\xFF\xFF\xFF"
    netscape = b"\x21\xFF\x0BNETSCAPE2.0\x03\x01" + struct.pack("<H", 0) + b"\x00"
    comment = b"\x21\xFE\x04demo\x00"
    frame = b"\x2C" + struct.pack("<HHHHB", 0, 0, 16, 16, 0) + b"\x02\x01\x00\x00"
    return header + gct + netscape + comment + frame + frame + b"\x3B"


def _make_bmp() -> bytes:
    dib = struct.pack("<IiiHHIIIIII", 40, 120, -60, 1, 24, 0, 0, 2835, 2835, 0, 0)
    file_hdr = b"BM" + struct.pack("<IHHI", 14 + len(dib), 0, 0, 54)
    return file_hdr + dib


def _make_webp_vp8x() -> bytes:
    vp8x_body = bytes([0x3E, 0, 0, 0]) + (99).to_bytes(3, "little") + (49).to_bytes(3, "little")
    vp8x = b"VP8X" + struct.pack("<I", len(vp8x_body)) + vp8x_body
    anmf = b"ANMF" + struct.pack("<I", 4) + b"\x00\x00\x00\x00"
    riff_body = b"WEBP" + vp8x + anmf + anmf
    return b"RIFF" + struct.pack("<I", len(riff_body)) + riff_body


def _make_wav() -> bytes:
    fmt = struct.pack("<HHIIHH", 1, 2, 16000, 64000, 4, 16)
    data = b"\x00" * 64000
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-exif-media-inspect"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_inspect_png_and_animation() -> None:
    raw = _make_png(with_meta=True, animated=True)
    res = mod.inspect_media(hex_data=raw.hex())
    assert res["format"] == "png"
    assert res["width"] == 64 and res["height"] == 32
    assert res["aspect_ratio"] == "2:1"
    assert res["color_type"] == "rgba"
    assert res["has_icc"] is True
    assert res["has_comments_or_text"] is True
    assert res["is_animated"] is True
    assert res["frame_count"] == 3
    assert res["details"]["bad_crc_chunks"] == 0


def test_inspect_jpeg_exif_and_gps_flag() -> None:
    raw = _make_jpeg_with_gps()
    b64 = base64.b64encode(raw).decode("ascii")
    res = mod.inspect_media(base64_data=b64)
    assert res["format"] == "jpeg"
    assert res["width"] == 640 and res["height"] == 480
    assert res["aspect_ratio"] == "4:3"
    assert res["has_exif"] is True
    assert res["has_gps_privacy_risk"] is True
    assert res["has_icc"] is True
    assert res["has_comments_or_text"] is True
    assert res["details"]["exif"]["tags"]["make"] == "Cam"
    assert res["details"]["exif"]["orientation"] == 6


def test_inspect_gif_bmp_webp_wav() -> None:
    gif = mod.inspect_media(hex_data=_make_gif_animated().hex())
    assert gif["format"] == "gif" and gif["is_animated"] is True and gif["frame_count"] == 2
    assert gif["has_comments_or_text"] is True

    bmp = mod.inspect_media(hex_data=_make_bmp().hex())
    assert bmp["format"] == "bmp" and bmp["width"] == 120 and bmp["height"] == 60
    assert bmp["details"]["top_down"] is True

    webp = mod.inspect_media(hex_data=_make_webp_vp8x().hex())
    assert webp["format"] == "webp" and webp["width"] == 100 and webp["height"] == 50
    assert webp["is_animated"] is True and webp["frame_count"] == 2

    wav = mod.inspect_media(hex_data=_make_wav().hex())
    assert wav["format"] == "wav" and wav["details"]["sample_rate"] == 16000
    assert wav["details"]["duration_seconds"] == 1.0


def test_privacy_risk_rating() -> None:
    high = mod.check_privacy_risks(hex_data=_make_jpeg_with_gps().hex())
    assert high["risk_level"] == "high"
    assert high["can_strip_in_place"] is True

    low = mod.check_privacy_risks(hex_data=_make_png(with_meta=True).hex())
    assert low["risk_level"] == "low"

    none_res = mod.check_privacy_risks(hex_data=_make_png(with_meta=False).hex())
    assert none_res["risk_level"] == "none"


def test_strip_metadata_png_and_jpeg(tmp_path: Path) -> None:
    png_path = tmp_path / "dirty.png"
    out_png = tmp_path / "clean.png"
    png_path.write_bytes(_make_png(with_meta=True))
    res_png = mod.strip_metadata(path=str(png_path), strip_icc=True, output_path=str(out_png))
    assert res_png["bytes_removed"] > 0
    assert "tEXt" in res_png["removed_items"]
    assert "iCCP" in res_png["removed_items"]
    assert res_png["remaining_privacy_flags"] == []
    assert out_png.is_file()

    jpg_res = mod.strip_metadata(hex_data=_make_jpeg_with_gps().hex(), strip_icc=False)
    assert "APP1" in jpg_res["removed_items"]
    assert "COM" in jpg_res["removed_items"]
    assert "APP2" not in jpg_res["removed_items"]
    after = mod.inspect_media(base64_data=jpg_res["cleaned_base64"])
    assert after["has_gps_privacy_risk"] is False
    assert after["has_icc"] is True
    assert after["width"] == 640 and after["height"] == 480


def test_batch_inspect() -> None:
    res = mod.batch_inspect([
        {"label": "a", "hex_data": _make_png().hex()},
        {"label": "b", "hex_data": _make_jpeg_with_gps().hex()},
        {"label": "bad", "hex_data": "00112233"},
    ])
    assert res["total"] == 3
    assert res["by_format"] == {"png": 1, "jpeg": 1}
    assert res["gps_risk_count"] == 1
    assert res["items"][2]["ok"] is False


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("inspect_media", {})["ok"] is False
    assert mod.handle_tool("inspect_media", {"hex_data": "ZZZZ"})["ok"] is False
    assert mod.handle_tool("strip_metadata", {"hex_data": _make_wav().hex()})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"hex_data": _make_wav().hex()})
    assert mod.main(["--tool", "inspect_media", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["format"] == "wav"
