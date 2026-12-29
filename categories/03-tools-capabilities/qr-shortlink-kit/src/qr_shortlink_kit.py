"""Pure-Python QR-style 2D matrix SVG/ASCII encoder, Base62 short-code generator, and UTM link builder."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

PLUGIN_ID = "superai-qr-shortlink-kit"
BASE62_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "encode_qr_matrix",
        "description": "Encode text or URL into a deterministic QR-style 2D matrix rendered as SVG, ASCII, or JSON matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string", "description": "Payload string to encode (1..512 UTF-8 bytes)."},
                "format": {
                    "type": "string",
                    "enum": ["svg", "ascii", "matrix"],
                    "default": "svg",
                    "description": "Output rendering format.",
                },
                "scale": {"type": "integer", "default": 4, "description": "Pixel size per module for SVG output."},
                "margin": {"type": "integer", "default": 2, "description": "Quiet-zone margin in modules."},
            },
            "required": ["data"],
        },
    },
    {
        "name": "generate_short_code",
        "description": "Generate a deterministic Base62 short code for an HTTP/HTTPS URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "HTTP or HTTPS URL."},
                "length": {"type": "integer", "default": 8, "description": "Short code length (4..16)."},
                "salt": {"type": "string", "default": "", "description": "Optional deterministic namespace salt."},
                "base_url": {"type": "string", "default": "https://superai.fan/s", "description": "Shortlink base URL."},
            },
            "required": ["url"],
        },
    },
    {
        "name": "build_utm_link",
        "description": "Build a clean URL with UTM campaign query parameters while preserving existing params and fragment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Base HTTP or HTTPS URL."},
                "source": {"type": "string", "description": "utm_source value."},
                "medium": {"type": "string", "description": "utm_medium value."},
                "campaign": {"type": "string", "description": "utm_campaign value."},
                "term": {"type": "string", "description": "Optional utm_term value."},
                "content": {"type": "string", "description": "Optional utm_content value."},
            },
            "required": ["url", "source", "medium", "campaign"],
        },
    },
]


def _validate_http_url(url: str) -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValueError("'url' must be a non-empty string.")
    cleaned = url.strip()
    parts = urlsplit(cleaned)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ValueError("Only valid http:// or https:// URLs are allowed.")
    return cleaned


def _to_base62(num: int) -> str:
    if num == 0:
        return BASE62_ALPHABET[0]
    chars: list[str] = []
    while num > 0:
        num, rem = divmod(num, 62)
        chars.append(BASE62_ALPHABET[rem])
    return "".join(reversed(chars))


def _place_finder(grid: list[list[int]], reserved: list[list[bool]], top: int, left: int) -> None:
    size = len(grid)
    for dy in range(-1, 8):
        for dx in range(-1, 8):
            y = top + dy
            x = left + dx
            if not (0 <= y < size and 0 <= x < size):
                continue
            reserved[y][x] = True
            if 0 <= dy <= 6 and 0 <= dx <= 6:
                on_border = dy in (0, 6) or dx in (0, 6)
                in_center = 2 <= dy <= 4 and 2 <= dx <= 4
                grid[y][x] = 1 if (on_border or in_center) else 0
            else:
                grid[y][x] = 0


def _place_alignment(grid: list[list[int]], reserved: list[list[bool]], cy: int, cx: int) -> None:
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            y = cy + dy
            x = cx + dx
            if reserved[y][x]:
                continue
            reserved[y][x] = True
            on_border = abs(dy) == 2 or abs(dx) == 2
            grid[y][x] = 1 if (on_border or (dy == 0 and dx == 0)) else 0


def build_qr_matrix(data: str) -> list[list[int]]:
    """Build a deterministic QR-style 2D binary matrix for the payload."""
    if not isinstance(data, str) or not data:
        raise ValueError("'data' must be a non-empty string.")
    raw = data.encode("utf-8")
    if len(raw) > 512:
        raise ValueError("Payload exceeds 512 UTF-8 bytes.")

    # Choose matrix dimension (version-style 21, 25, 29, 33)
    if len(raw) <= 24:
        size = 21
    elif len(raw) <= 64:
        size = 25
    elif len(raw) <= 180:
        size = 29
    else:
        size = 33

    grid = [[0 for _ in range(size)] for _ in range(size)]
    reserved = [[False for _ in range(size)] for _ in range(size)]

    # Finder patterns + separators
    _place_finder(grid, reserved, 0, 0)
    _place_finder(grid, reserved, 0, size - 7)
    _place_finder(grid, reserved, size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        bit = 1 if i % 2 == 0 else 0
        grid[6][i] = bit
        reserved[6][i] = True
        grid[i][6] = bit
        reserved[i][6] = True

    # Alignment pattern for larger matrices
    if size >= 25:
        _place_alignment(grid, reserved, size - 7, size - 7)

    # Reserve format info strips & dark module
    grid[size - 8][8] = 1
    reserved[size - 8][8] = True
    for i in range(9):
        reserved[8][i] = True
        reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True

    # Deterministic bit stream: byte-mode header + length + payload + SHA-256 parity tail
    digest = hashlib.sha256(raw).digest()
    stream_bytes = bytes([0x40, len(raw) & 0xFF]) + raw + digest
    bits: list[int] = []
    for b in stream_bytes:
        for shift in range(7, -1, -1):
            bits.append((b >> shift) & 1)

    # Format strip bits derived deterministically from payload digest
    for i in range(8):
        fbit = (digest[i % len(digest)] >> (i % 8)) & 1
        if i < 6:
            grid[8][i] = fbit
            grid[i][8] = fbit
        grid[8][size - 1 - i] = fbit
        grid[size - 1 - i][8] = fbit

    # Zigzag data module placement with standard mask (r + c) % 2 == 0
    bit_idx = 0
    col = size - 1
    going_up = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if going_up else range(size)
        for row in rows:
            for c in (col, col - 1):
                if reserved[row][c]:
                    continue
                if bit_idx < len(bits):
                    val = bits[bit_idx]
                    bit_idx += 1
                else:
                    # Pad remaining modules deterministically
                    pad_byte = digest[(bit_idx // 8) % len(digest)]
                    val = (pad_byte >> (bit_idx % 8)) & 1
                    bit_idx += 1
                if (row + c) % 2 == 0:
                    val ^= 1
                grid[row][c] = val
        going_up = not going_up
        col -= 2
    return grid


def render_svg(matrix: list[list[int]], scale: int = 4, margin: int = 2) -> str:
    """Render a 2D binary matrix as a clean inline SVG document."""
    if scale < 1 or scale > 32:
        raise ValueError("'scale' must be between 1 and 32.")
    if margin < 0 or margin > 16:
        raise ValueError("'margin' must be between 0 and 16.")
    size = len(matrix)
    dim = (size + 2 * margin) * scale
    rects: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{dim}" height="{dim}" viewBox="0 0 {dim} {dim}" role="img">',
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>',
    ]
    for r, row in enumerate(matrix):
        for c, cell in enumerate(row):
            if cell:
                x = (c + margin) * scale
                y = (r + margin) * scale
                rects.append(f'<rect x="{x}" y="{y}" width="{scale}" height="{scale}" fill="#111111"/>')
    rects.append("</svg>")
    return "".join(rects)


def render_ascii(matrix: list[list[int]], margin: int = 1) -> str:
    """Render a 2D binary matrix as compact ASCII block art."""
    if margin < 0 or margin > 8:
        raise ValueError("'margin' must be between 0 and 8.")
    pad_row = [0] * (len(matrix) + 2 * margin)
    padded = [pad_row for _ in range(margin)]
    for row in matrix:
        padded.append(([0] * margin) + row + ([0] * margin))
    padded.extend(pad_row for _ in range(margin))
    return "\n".join("".join("##" if cell else "  " for cell in row) for row in padded)


def generate_short_code(
    url: str,
    length: int = 8,
    salt: str = "",
    base_url: str = "https://superai.fan/s",
) -> dict[str, Any]:
    """Generate a deterministic Base62 short code from a validated URL."""
    clean_url = _validate_http_url(url)
    clean_base = _validate_http_url(base_url).rstrip("/")
    if not (4 <= length <= 16):
        raise ValueError("'length' must be between 4 and 16.")
    digest = hashlib.sha256(f"{salt}|{clean_url}".encode("utf-8")).digest()
    encoded = _to_base62(int.from_bytes(digest, "big"))
    code = encoded[:length].rjust(length, "0")
    return {
        "url": clean_url,
        "code": code,
        "short_url": f"{clean_base}/{code}",
        "length": length,
        "algorithm": "sha256-base62",
    }


def build_utm_link(
    url: str,
    source: str,
    medium: str,
    campaign: str,
    term: str | None = None,
    content: str | None = None,
) -> dict[str, Any]:
    """Build a UTM-tagged URL preserving existing query params and fragments."""
    clean_url = _validate_http_url(url)
    parts = urlsplit(clean_url)
    params = dict(parse_qsl(parts.query, keep_blank_values=True))
    utm_updates = {
        "utm_source": source.strip(),
        "utm_medium": medium.strip(),
        "utm_campaign": campaign.strip(),
    }
    if any(not v for v in utm_updates.values()):
        raise ValueError("'source', 'medium', and 'campaign' must be non-empty.")
    if term is not None and term.strip():
        utm_updates["utm_term"] = term.strip()
    if content is not None and content.strip():
        utm_updates["utm_content"] = content.strip()
    params.update(utm_updates)
    new_query = urlencode(params)
    final_url = urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))
    return {"url": final_url, "utm": utm_updates, "total_params": len(params)}


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch MCP tool invocation."""
    try:
        if tool_name == "encode_qr_matrix":
            data = str(arguments.get("data", ""))
            fmt = str(arguments.get("format", "svg")).lower()
            scale = int(arguments.get("scale", 4))
            margin = int(arguments.get("margin", 2))
            matrix = build_qr_matrix(data)
            if fmt == "svg":
                output: Any = render_svg(matrix, scale=scale, margin=margin)
            elif fmt == "ascii":
                output = render_ascii(matrix, margin=min(margin, 8))
            elif fmt == "matrix":
                output = matrix
            else:
                raise ValueError("format must be one of: svg, ascii, matrix.")
            return {
                "ok": True,
                "result": {
                    "format": fmt,
                    "size": len(matrix),
                    "output": output,
                },
            }
        if tool_name == "generate_short_code":
            return {
                "ok": True,
                "result": generate_short_code(
                    url=str(arguments.get("url", "")),
                    length=int(arguments.get("length", 8)),
                    salt=str(arguments.get("salt", "")),
                    base_url=str(arguments.get("base_url", "https://superai.fan/s")),
                ),
            }
        if tool_name == "build_utm_link":
            return {
                "ok": True,
                "result": build_utm_link(
                    url=str(arguments.get("url", "")),
                    source=str(arguments.get("source", "")),
                    medium=str(arguments.get("medium", "")),
                    campaign=str(arguments.get("campaign", "")),
                    term=arguments.get("term"),
                    content=arguments.get("content"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="QR Shortlink Kit CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(args.args)
        if not isinstance(payload, dict):
            raise ValueError("--args must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
