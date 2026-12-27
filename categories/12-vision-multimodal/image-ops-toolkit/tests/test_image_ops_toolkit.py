"""Tests for image-ops-toolkit."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import image_ops_toolkit as mod


def _make_png(width: int, height: int) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr_chunk = struct.pack(">I4s", len(ihdr), b"IHDR") + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * width for _ in range(height))
    idat = zlib.compress(raw)
    idat_chunk = struct.pack(">I4s", len(idat), b"IDAT") + idat + struct.pack(">I", zlib.crc32(b"IDAT" + idat) & 0xFFFFFFFF)
    iend_chunk = struct.pack(">I4s", 0, b"IEND") + struct.pack(">I", zlib.crc32(b"IEND") & 0xFFFFFFFF)
    return sig + ihdr_chunk + idat_chunk + iend_chunk


def _sample_rgb_pixels(width: int, height: int) -> bytes:
    buf = bytearray()
    for y in range(height):
        for x in range(width):
            buf.extend((min(255, x * 20), min(255, y * 30), 100))
    return bytes(buf)


def test_manifest_contract() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID == "superai-image-ops-toolkit"
    assert data["category"] == "视觉与多模态"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True


def test_inspect_png_header(tmp_path: Path) -> None:
    png_file = tmp_path / "sample.png"
    png_file.write_bytes(_make_png(12, 8))
    res = mod.handle_tool("inspect_image", {"path": str(png_file)})
    assert res["ok"] is True
    info = res["result"]
    assert info["format"] == "PNG"
    assert info["width"] == 12
    assert info["height"] == 8
    assert info["color_type"] == "rgb"
    assert info["ihdr_crc_valid"] is True


def test_inspect_bmp_and_ppm(tmp_path: Path) -> None:
    pixels = _sample_rgb_pixels(6, 4)
    bmp = tmp_path / "sample.bmp"
    ppm = tmp_path / "sample.ppm"
    bmp.write_bytes(mod.encode_bmp(6, 4, pixels))
    ppm.write_bytes(mod.encode_ppm(6, 4, pixels))

    r_bmp = mod.handle_tool("inspect_image", {"path": str(bmp)})
    r_ppm = mod.handle_tool("inspect_image", {"path": str(ppm)})
    assert r_bmp["ok"] and r_bmp["result"]["format"] == "BMP" and r_bmp["result"]["width"] == 6
    assert r_ppm["ok"] and r_ppm["result"]["format"] == "PPM" and r_ppm["result"]["height"] == 4


def test_process_image_pipeline(tmp_path: Path) -> None:
    src = tmp_path / "in.bmp"
    dst = tmp_path / "out.ppm"
    src.write_bytes(mod.encode_bmp(8, 8, _sample_rgb_pixels(8, 8)))
    res = mod.handle_tool(
        "process_image",
        {
            "input_path": str(src),
            "output_path": str(dst),
            "operations": [
                {"op": "crop", "x": 1, "y": 1, "width": 6, "height": 6},
                {"op": "resize", "width": 12, "height": 10},
                {"op": "grayscale"},
                {"op": "brightness", "delta": 20},
                {"op": "invert"},
                {"op": "watermark", "step": 4, "alpha": 0.5},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["width"] == 12
    assert res["result"]["height"] == 10
    assert res["result"]["operations_applied"] == 6
    w, h, px = mod.decode_raster(dst.read_bytes())
    assert (w, h, len(px)) == (12, 10, 12 * 10 * 3)


def test_export_svg_badge() -> None:
    res = mod.handle_tool("export_svg_badge", {"label": "image", "value": "24-bit", "color": "#1e40af"})
    assert res["ok"] is True
    svg = res["result"]["svg"]
    assert svg.startswith("<svg ") and "image" in svg and "24-bit" in svg


def test_error_handling(tmp_path: Path) -> None:
    assert mod.handle_tool("inspect_image", {"path": str(tmp_path / "missing.bmp")})["ok"] is False
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"NOT_AN_IMAGE")
    assert mod.handle_tool("inspect_image", {"path": str(bad)})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("export_svg_badge", {"label": "", "value": "x"})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    rc = mod.main(["--tool", "export_svg_badge", "--args", json.dumps({"label": "ok", "value": "yes"})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
