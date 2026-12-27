"""Pure-Python 3.12 stdlib image header inspector & BMP/PPM pixel processor."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import struct
import sys
from typing import Any
import zlib

PLUGIN_ID = "superai-image-ops-toolkit"

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_COLOR_TYPES = {
    0: "grayscale",
    2: "rgb",
    3: "indexed",
    4: "grayscale_alpha",
    6: "rgba",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_image",
        "description": "Inspect BMP, PPM (P3/P6), or PNG image headers and metadata without external libraries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the BMP, PPM, or PNG image file."}
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "process_image",
        "description": "Apply crop, nearest-neighbor resize, grayscale, invert, brightness, or tiled watermark to an uncompressed 24-bit BMP or P6 PPM image.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string", "description": "Input uncompressed BMP or P6 PPM file path."},
                "output_path": {"type": "string", "description": "Output BMP or PPM file path."},
                "operations": {
                    "type": "array",
                    "description": "Ordered list of operations to apply.",
                    "items": {"type": "object"},
                },
            },
            "required": ["input_path", "output_path", "operations"],
            "additionalProperties": False,
        },
    },
    {
        "name": "export_svg_badge",
        "description": "Export a standalone vector SVG badge displaying a label and value.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "Left-side badge label."},
                "value": {"type": "string", "description": "Right-side badge value."},
                "color": {"type": "string", "description": "Hex accent color for the value segment."},
            },
            "required": ["label", "value"],
            "additionalProperties": False,
        },
    },
]


def _clamp_byte(val: float) -> int:
    return max(0, min(255, int(round(val))))


def _inspect_png(data: bytes) -> dict[str, Any]:
    if len(data) < 33 or data[:8] != _PNG_SIGNATURE:
        raise ValueError("Invalid PNG signature or truncated header")
    length, chunk_type = struct.unpack(">I4s", data[8:16])
    if chunk_type != b"IHDR" or length != 13:
        raise ValueError("PNG missing valid IHDR chunk")
    ihdr = data[16:29]
    width, height, bit_depth, color_type, compression, filter_method, interlace = struct.unpack(
        ">IIBBBBB", ihdr
    )
    ihdr_crc = struct.unpack(">I", data[29:33])[0]
    computed_crc = zlib.crc32(chunk_type + ihdr) & 0xFFFFFFFF

    chunks: list[dict[str, Any]] = []
    offset = 8
    while offset + 12 <= len(data) and len(chunks) < 64:
        c_len, c_type = struct.unpack(">I4s", data[offset : offset + 8])
        c_end = offset + 8 + c_len
        if c_end + 4 > len(data):
            break
        chunks.append({"type": c_type.decode("ascii", errors="replace"), "length": c_len})
        offset = c_end + 4
        if c_type == b"IEND":
            break

    return {
        "format": "PNG",
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "color_type": _PNG_COLOR_TYPES.get(color_type, f"unknown_{color_type}"),
        "compression": compression,
        "filter_method": filter_method,
        "interlaced": interlace != 0,
        "ihdr_crc_valid": ihdr_crc == computed_crc,
        "chunks": chunks,
        "bytes": len(data),
    }


def _inspect_bmp(data: bytes) -> dict[str, Any]:
    if len(data) < 54 or data[:2] != b"BM":
        raise ValueError("Invalid BMP signature or truncated header")
    file_size, _r1, _r2, pixel_offset = struct.unpack("<IHHI", data[2:14])
    dib_size, width, height, planes, bpp, compression, image_size = struct.unpack(
        "<IiiHHII", data[14:38]
    )
    return {
        "format": "BMP",
        "width": abs(width),
        "height": abs(height),
        "top_down": height < 0,
        "planes": planes,
        "bit_depth": bpp,
        "compression": compression,
        "dib_header_size": dib_size,
        "pixel_offset": pixel_offset,
        "declared_file_size": file_size,
        "image_size": image_size,
        "bytes": len(data),
    }


def _read_ppm_tokens(data: bytes, count: int) -> tuple[list[bytes], int]:
    tokens: list[bytes] = []
    i = 0
    n = len(data)
    while i < n and len(tokens) < count:
        b = data[i : i + 1]
        if b in (b" ", b"\t", b"\r", b"\n"):
            i += 1
            continue
        if b == b"#":
            nl = data.find(b"\n", i)
            i = n if nl == -1 else nl + 1
            continue
        start = i
        while i < n and data[i : i + 1] not in (b" ", b"\t", b"\r", b"\n", b"#"):
            i += 1
        tokens.append(data[start:i])
    if len(tokens) < count:
        raise ValueError("Truncated PPM header")
    if i < n and data[i : i + 1] in (b" ", b"\t", b"\r", b"\n"):
        i += 1
    return tokens, i


def _inspect_ppm(data: bytes) -> dict[str, Any]:
    tokens, payload_offset = _read_ppm_tokens(data, 4)
    magic = tokens[0].decode("ascii", errors="replace")
    if magic not in ("P3", "P6"):
        raise ValueError(f"Unsupported PPM magic: {magic}")
    width, height, maxval = int(tokens[1]), int(tokens[2]), int(tokens[3])
    return {
        "format": "PPM",
        "variant": magic,
        "width": width,
        "height": height,
        "maxval": maxval,
        "bit_depth": 24 if maxval == 255 else 48,
        "payload_offset": payload_offset,
        "bytes": len(data),
    }


def inspect_image_bytes(data: bytes) -> dict[str, Any]:
    if data.startswith(_PNG_SIGNATURE):
        return _inspect_png(data)
    if data.startswith(b"BM"):
        return _inspect_bmp(data)
    if data.startswith((b"P3", b"P6")):
        return _inspect_ppm(data)
    raise ValueError("Unsupported image format (expected BMP, PPM, or PNG)")


def decode_raster(data: bytes) -> tuple[int, int, bytearray]:
    """Decode uncompressed 24-bit BMP or P6 PPM into RGB bytearray (top-down)."""
    if data.startswith(b"BM"):
        info = _inspect_bmp(data)
        if info["bit_depth"] != 24 or info["compression"] != 0:
            raise ValueError("Only uncompressed 24-bit BMP images are supported for pixel ops")
        w, h, offset = info["width"], info["height"], info["pixel_offset"]
        row_stride = ((w * 3 + 3) // 4) * 4
        if offset + row_stride * h > len(data):
            raise ValueError("Truncated BMP pixel payload")
        pixels = bytearray(w * h * 3)
        for y in range(h):
            src_y = y if info["top_down"] else (h - 1 - y)
            src_row = offset + src_y * row_stride
            dst_row = y * w * 3
            for x in range(w):
                b, g, r = data[src_row + x * 3 : src_row + x * 3 + 3]
                pixels[dst_row + x * 3 : dst_row + x * 3 + 3] = bytes((r, g, b))
        return w, h, pixels
    if data.startswith(b"P6"):
        info = _inspect_ppm(data)
        if info["maxval"] != 255:
            raise ValueError("Only maxval=255 P6 PPM images are supported for pixel ops")
        w, h, offset = info["width"], info["height"], info["payload_offset"]
        need = w * h * 3
        if offset + need > len(data):
            raise ValueError("Truncated PPM pixel payload")
        return w, h, bytearray(data[offset : offset + need])
    raise ValueError("Pixel processing supports uncompressed 24-bit BMP or P6 PPM")


def encode_bmp(width: int, height: int, pixels: bytes | bytearray) -> bytes:
    row_stride = ((width * 3 + 3) // 4) * 4
    pad = b"\x00" * (row_stride - width * 3)
    rows: list[bytes] = []
    for y in range(height - 1, -1, -1):
        row = bytearray()
        base = y * width * 3
        for x in range(width):
            r, g, b = pixels[base + x * 3 : base + x * 3 + 3]
            row.extend((b, g, r))
        row.extend(pad)
        rows.append(bytes(row))
    raw = b"".join(rows)
    file_size = 54 + len(raw)
    file_header = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, 54)
    dib_header = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(raw), 2835, 2835, 0, 0)
    return file_header + dib_header + raw


def encode_ppm(width: int, height: int, pixels: bytes | bytearray) -> bytes:
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    return header + bytes(pixels)


def _apply_op(width: int, height: int, pixels: bytearray, op: dict[str, Any]) -> tuple[int, int, bytearray]:
    kind = str(op.get("op", "")).strip().lower()
    if kind == "grayscale":
        out = bytearray(len(pixels))
        for i in range(0, len(pixels), 3):
            y = _clamp_byte(0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2])
            out[i] = out[i + 1] = out[i + 2] = y
        return width, height, out
    if kind == "invert":
        return width, height, bytearray(255 - b for b in pixels)
    if kind == "brightness":
        delta = float(op.get("delta", 0))
        return width, height, bytearray(_clamp_byte(b + delta) for b in pixels)
    if kind == "crop":
        x0 = max(0, int(op.get("x", 0)))
        y0 = max(0, int(op.get("y", 0)))
        cw = int(op.get("width", width - x0))
        ch = int(op.get("height", height - y0))
        if cw <= 0 or ch <= 0 or x0 + cw > width or y0 + ch > height:
            raise ValueError("Crop region out of bounds")
        out = bytearray(cw * ch * 3)
        for dy in range(ch):
            src_start = ((y0 + dy) * width + x0) * 3
            dst_start = dy * cw * 3
            out[dst_start : dst_start + cw * 3] = pixels[src_start : src_start + cw * 3]
        return cw, ch, out
    if kind == "resize":
        nw = int(op.get("width", width))
        nh = int(op.get("height", height))
        if nw <= 0 or nh <= 0 or nw > 4096 or nh > 4096:
            raise ValueError("Resize dimensions must be in 1..4096")
        out = bytearray(nw * nh * 3)
        for dy in range(nh):
            sy = min(height - 1, int(dy * height / nh))
            for dx in range(nw):
                sx = min(width - 1, int(dx * width / nw))
                s_idx = (sy * width + sx) * 3
                d_idx = (dy * nw + dx) * 3
                out[d_idx : d_idx + 3] = pixels[s_idx : s_idx + 3]
        return nw, nh, out
    if kind == "watermark":
        step = max(2, int(op.get("step", 8)))
        alpha = max(0.0, min(1.0, float(op.get("alpha", 0.35))))
        color = op.get("color", [255, 255, 255])
        wr, wg, wb = (int(color[0]), int(color[1]), int(color[2]))
        out = bytearray(pixels)
        for y in range(height):
            for x in range(width):
                if (x + y) % step == 0 or (x % (step * 2) == 0 and y % step < 2):
                    idx = (y * width + x) * 3
                    out[idx] = _clamp_byte(out[idx] * (1 - alpha) + wr * alpha)
                    out[idx + 1] = _clamp_byte(out[idx + 1] * (1 - alpha) + wg * alpha)
                    out[idx + 2] = _clamp_byte(out[idx + 2] * (1 - alpha) + wb * alpha)
        return width, height, out
    raise ValueError(f"Unsupported operation: {kind!r}")


def export_svg_badge(label: str, value: str, color: str = "#2b6cb0") -> dict[str, Any]:
    if not label.strip() or not value.strip():
        raise ValueError("Both label and value must be non-empty")
    safe_color = color if color.startswith("#") and len(color) in (4, 7) else "#2b6cb0"
    label_w = max(48, len(label) * 7 + 16)
    value_w = max(48, len(value) * 7 + 16)
    total_w = label_w + value_w
    esc_label = html.escape(label)
    esc_value = html.escape(value)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="24" '
        f'viewBox="0 0 {total_w} 24" role="img" aria-label="{esc_label}: {esc_value}">'
        f'<rect width="{total_w}" height="24" rx="4" fill="#334155"/>'
        f'<rect x="{label_w}" width="{value_w}" height="24" rx="4" fill="{safe_color}"/>'
        f'<rect x="{label_w}" width="6" height="24" fill="{safe_color}"/>'
        f'<g fill="#ffffff" font-family="system-ui,sans-serif" font-size="11" text-anchor="middle">'
        f'<text x="{label_w / 2:.1f}" y="16">{esc_label}</text>'
        f'<text x="{label_w + value_w / 2:.1f}" y="16">{esc_value}</text>'
        f"</g></svg>"
    )
    return {"svg": svg, "width": total_w, "height": 24, "bytes": len(svg.encode("utf-8"))}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "inspect_image":
            path = Path(str(args["path"]))
            if not path.is_file():
                return {"ok": False, "error": f"Image file not found: {path.name}"}
            return {"ok": True, "result": inspect_image_bytes(path.read_bytes())}
        if tool_name == "process_image":
            in_path = Path(str(args["input_path"]))
            out_path = Path(str(args["output_path"]))
            ops = args.get("operations", [])
            if not in_path.is_file():
                return {"ok": False, "error": f"Input file not found: {in_path.name}"}
            if not isinstance(ops, list) or not ops:
                return {"ok": False, "error": "operations must be a non-empty list"}
            w, h, pixels = decode_raster(in_path.read_bytes())
            for op in ops:
                if not isinstance(op, dict):
                    return {"ok": False, "error": "Each operation must be an object"}
                w, h, pixels = _apply_op(w, h, pixels, op)
            encoded = encode_ppm(w, h, pixels) if out_path.suffix.lower() == ".ppm" else encode_bmp(w, h, pixels)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(encoded)
            return {
                "ok": True,
                "result": {
                    "output_path": str(out_path),
                    "format": "PPM" if out_path.suffix.lower() == ".ppm" else "BMP",
                    "width": w,
                    "height": h,
                    "operations_applied": len(ops),
                    "bytes": len(encoded),
                },
            }
        if tool_name == "export_svg_badge":
            return {
                "ok": True,
                "result": export_svg_badge(
                    str(args.get("label", "")),
                    str(args.get("value", "")),
                    str(args.get("color", "#2b6cb0")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Image Ops Toolkit CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Either --list-tools or --tool is required")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    result = handle_tool(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
