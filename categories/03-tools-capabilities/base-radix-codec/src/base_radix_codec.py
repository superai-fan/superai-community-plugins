"""Pure-stdlib multi-radix, Base32/58, Varint/ZigZag/VLQ, bitmask, and hex dump codec."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-base-radix-codec"

_DIGITS36 = "0123456789abcdefghijklmnopqrstuvwxyz"
_BASE32_ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
_BASE58_ALPHA = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_radix",
        "description": "Convert an integer across bases 2..36 with endianness and byte representations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": ["string", "integer"]},
                "from_base": {"type": "integer"},
                "to_base": {"type": "integer"},
                "byte_width": {"type": "integer"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "encode_decode_bytes",
        "description": "Encode or decode bytes using hex, base32 (RFC 4648), or base58.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string"},
                "input_encoding": {"type": "string", "enum": ["utf-8", "hex"]},
                "codec": {"type": "string", "enum": ["hex", "base32", "base58"]},
                "mode": {"type": "string", "enum": ["encode", "decode"]},
            },
            "required": ["data", "codec", "mode"],
        },
    },
    {
        "name": "varint_codec",
        "description": "Encode or decode unsigned LEB128 varint, signed zigzag, or MIDI VLQ integers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["encode", "decode"]},
                "encoding": {"type": "string", "enum": ["varint", "zigzag", "vlq"]},
                "value": {"type": "integer"},
                "hex_bytes": {"type": "string"},
            },
            "required": ["mode", "encoding"],
        },
    },
    {
        "name": "inspect_bitmask",
        "description": "Inspect set bit positions, named bitflags, popcount, and complement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": ["string", "integer"]},
                "bit_width": {"type": "integer"},
                "flags": {"type": "object"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "format_hex_dump",
        "description": "Format UTF-8 text or hex bytes into a classic hex dump with ASCII sidebar.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string"},
                "input_encoding": {"type": "string", "enum": ["utf-8", "hex"]},
                "bytes_per_line": {"type": "integer"},
            },
            "required": ["data"],
        },
    },
]


def _int_to_base(num: int, base: int) -> str:
    if base < 2 or base > 36:
        raise ValueError("base must be between 2 and 36")
    if num == 0:
        return "0"
    neg = num < 0
    val = -num
    chars: list[str] = []
    while val > 0:
        val, rem = divmod(val, base)
        chars.append(_DIGITS36[rem])
    if neg:
        chars.append("-")
    return "".join(reversed(chars))


def _parse_int_auto(value: str | int, from_base: int | None = None) -> int:
    if isinstance(value, bool):
        raise ValueError("boolean is not a valid integer input")
    if isinstance(value, int):
        return value
    raw = str(value).strip().replace("_", "")
    if not raw:
        raise ValueError("value must be non-empty")
    if from_base is not None:
        if from_base < 2 or from_base > 36:
            raise ValueError("from_base must be between 2 and 36")
        return int(raw, from_base)
    return int(raw, 0)


def convert_radix(
    value: str | int,
    from_base: int | None = None,
    to_base: int | None = None,
    byte_width: int | None = None,
) -> dict[str, Any]:
    """Convert an integer across standard radices and show endian byte layouts."""
    num = _parse_int_auto(value, from_base)
    res: dict[str, Any] = {
        "decimal": num,
        "binary": ("-" if num < 0 else "") + "0b" + format(abs(num), "b"),
        "octal": ("-" if num < 0 else "") + "0o" + format(abs(num), "o"),
        "hex": ("-" if num < 0 else "") + "0x" + format(abs(num), "x"),
        "base32_radix": _int_to_base(num, 32),
        "base36": _int_to_base(num, 36),
        "bit_length": abs(num).bit_length(),
    }
    if to_base is not None:
        res["target_base"] = to_base
        res["target_value"] = _int_to_base(num, to_base)
    if num >= 0:
        min_bytes = max(1, (num.bit_length() + 7) // 8)
        width = max(min_bytes, int(byte_width)) if byte_width is not None else min_bytes
        if width <= 64:
            res["big_endian_hex"] = num.to_bytes(width, "big").hex(" ")
            res["little_endian_hex"] = num.to_bytes(width, "little").hex(" ")
    return res


def _b32_encode(raw: bytes) -> str:
    if not raw:
        return ""
    bits = "".join(f"{b:08b}" for b in raw)
    rem = len(bits) % 5
    if rem:
        bits += "0" * (5 - rem)
    out = [_BASE32_ALPHA[int(bits[i : i + 5], 2)] for i in range(0, len(bits), 5)]
    while len(out) % 8 != 0:
        out.append("=")
    return "".join(out)


def _b32_decode(text: str) -> bytes:
    cleaned = text.strip().replace(" ", "").upper().rstrip("=")
    if not cleaned:
        return b""
    lookup = {ch: idx for idx, ch in enumerate(_BASE32_ALPHA)}
    bits_list: list[str] = []
    for ch in cleaned:
        if ch not in lookup:
            raise ValueError(f"Invalid Base32 character: {ch!r}")
        bits_list.append(f"{lookup[ch]:05b}")
    bits = "".join(bits_list)
    byte_count = len(bits) // 8
    return bytes(int(bits[i * 8 : (i + 1) * 8], 2) for i in range(byte_count))


def _b58_encode(raw: bytes) -> str:
    if not raw:
        return ""
    leading_zeros = len(raw) - len(raw.lstrip(b"\x00"))
    num = int.from_bytes(raw, "big")
    chars: list[str] = []
    while num > 0:
        num, rem = divmod(num, 58)
        chars.append(_BASE58_ALPHA[rem])
    return ("1" * leading_zeros) + "".join(reversed(chars))


def _b58_decode(text: str) -> bytes:
    cleaned = text.strip()
    if not cleaned:
        return b""
    lookup = {ch: idx for idx, ch in enumerate(_BASE58_ALPHA)}
    leading_ones = len(cleaned) - len(cleaned.lstrip("1"))
    num = 0
    for ch in cleaned:
        if ch not in lookup:
            raise ValueError(f"Invalid Base58 character: {ch!r}")
        num = num * 58 + lookup[ch]
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num > 0 else b""
    return (b"\x00" * leading_ones) + body


def _read_bytes(data: str, input_encoding: str) -> bytes:
    if input_encoding == "utf-8":
        return data.encode("utf-8")
    if input_encoding == "hex":
        cleaned = data.strip().replace(" ", "").replace(":", "")
        if cleaned.lower().startswith("0x"):
            cleaned = cleaned[2:]
        if len(cleaned) % 2 != 0:
            raise ValueError("Hex input must have even number of hex digits")
        return bytes.fromhex(cleaned)
    raise ValueError("input_encoding must be 'utf-8' or 'hex'")


def encode_decode_bytes(data: str, codec: str, mode: str, input_encoding: str = "utf-8") -> dict[str, Any]:
    """Encode or decode bytes using hex, base32, or base58."""
    if codec not in ("hex", "base32", "base58"):
        raise ValueError("codec must be 'hex', 'base32', or 'base58'")
    if mode not in ("encode", "decode"):
        raise ValueError("mode must be 'encode' or 'decode'")

    if mode == "encode":
        raw = _read_bytes(data, input_encoding)
        if codec == "hex":
            out = raw.hex()
        elif codec == "base32":
            out = _b32_encode(raw)
        else:
            out = _b58_encode(raw)
        return {"codec": codec, "mode": mode, "byte_length": len(raw), "output": out}

    if codec == "hex":
        raw = _read_bytes(data, "hex")
    elif codec == "base32":
        raw = _b32_decode(data)
    else:
        raw = _b58_decode(data)
    utf8_text: str | None = None
    try:
        utf8_text = raw.decode("utf-8")
    except UnicodeDecodeError:
        utf8_text = None
    return {"codec": codec, "mode": mode, "byte_length": len(raw), "hex": raw.hex(), "utf8": utf8_text}


def _encode_leb128(n: int) -> bytes:
    if n < 0:
        raise ValueError("Unsigned varint requires non-negative integer")
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


def _decode_leb128(raw: bytes) -> int:
    if not raw:
        raise ValueError("Empty varint byte stream")
    result = 0
    shift = 0
    for idx, b in enumerate(raw):
        result |= (b & 0x7F) << shift
        if (b & 0x80) == 0:
            if idx != len(raw) - 1:
                raise ValueError("Trailing bytes after terminated varint")
            return result
        shift += 7
        if shift > 128:
            raise ValueError("Varint overflow")
    raise ValueError("Unterminated varint byte stream")


def _encode_vlq(n: int) -> bytes:
    if n < 0:
        raise ValueError("VLQ requires non-negative integer")
    chunks = [n & 0x7F]
    n >>= 7
    while n > 0:
        chunks.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(chunks))


def _decode_vlq(raw: bytes) -> int:
    if not raw:
        raise ValueError("Empty VLQ byte stream")
    result = 0
    for idx, b in enumerate(raw):
        result = (result << 7) | (b & 0x7F)
        if (b & 0x80) == 0:
            if idx != len(raw) - 1:
                raise ValueError("Trailing bytes after terminated VLQ")
            return result
    raise ValueError("Unterminated VLQ byte stream")


def varint_codec(
    mode: str,
    encoding: str,
    value: int | None = None,
    hex_bytes: str | None = None,
) -> dict[str, Any]:
    """Encode or decode varint (LEB128), zigzag, or MIDI VLQ integers."""
    if encoding not in ("varint", "zigzag", "vlq"):
        raise ValueError("encoding must be 'varint', 'zigzag', or 'vlq'")
    if mode == "encode":
        if value is None or isinstance(value, bool):
            raise ValueError("value (integer) is required for encode")
        iv = int(value)
        if encoding == "varint":
            raw = _encode_leb128(iv)
        elif encoding == "zigzag":
            zz = (iv << 1) if iv >= 0 else ((-iv << 1) - 1)
            raw = _encode_leb128(zz)
        else:
            raw = _encode_vlq(iv)
        return {"mode": "encode", "encoding": encoding, "value": iv, "byte_length": len(raw), "hex": raw.hex(" ")}
    if mode == "decode":
        if not hex_bytes:
            raise ValueError("hex_bytes is required for decode")
        raw = _read_bytes(hex_bytes, "hex")
        if encoding == "varint":
            decoded = _decode_leb128(raw)
        elif encoding == "zigzag":
            zz = _decode_leb128(raw)
            decoded = (zz >> 1) ^ -(zz & 1)
        else:
            decoded = _decode_vlq(raw)
        return {"mode": "decode", "encoding": encoding, "hex": raw.hex(" "), "value": decoded}
    raise ValueError("mode must be 'encode' or 'decode'")


def inspect_bitmask(value: str | int, bit_width: int = 8, flags: dict[str, int] | None = None) -> dict[str, Any]:
    """Inspect set bit positions, popcount, complement, and named bitflags."""
    if bit_width < 1 or bit_width > 64:
        raise ValueError("bit_width must be between 1 and 64")
    num = _parse_int_auto(value)
    if num < 0:
        raise ValueError("value must be non-negative for bitmask inspection")
    mask_all = (1 << bit_width) - 1
    set_bits = [bit for bit in range(max(bit_width, num.bit_length())) if (num >> bit) & 1]
    padded_bin = format(num & mask_all, f"0{bit_width}b")
    flag_status: dict[str, bool] = {}
    active_flags: list[str] = []
    if isinstance(flags, dict):
        for name, fmask in flags.items():
            fm = _parse_int_auto(fmask)
            is_set = (num & fm) == fm and fm != 0
            flag_status[str(name)] = is_set
            if is_set:
                active_flags.append(str(name))
    return {
        "decimal": num,
        "hex": f"0x{num:x}",
        "binary": padded_bin,
        "bit_width": bit_width,
        "popcount": num.bit_count(),
        "set_bits": set_bits,
        "complement_hex": f"0x{(~num & mask_all):x}",
        "active_flags": active_flags,
        "flag_status": flag_status,
    }


def format_hex_dump(data: str, input_encoding: str = "utf-8", bytes_per_line: int = 16) -> dict[str, Any]:
    """Render a classic hex dump with offsets and ASCII sidebar."""
    if bytes_per_line < 4 or bytes_per_line > 32:
        raise ValueError("bytes_per_line must be between 4 and 32")
    raw = _read_bytes(data, input_encoding)
    lines: list[str] = []
    for offset in range(0, len(raw), bytes_per_line):
        chunk = raw[offset : offset + bytes_per_line]
        hex_part = " ".join(f"{b:02x}" for b in chunk).ljust(bytes_per_line * 3 - 1)
        ascii_part = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in chunk)
        lines.append(f"{offset:08x}  {hex_part}  |{ascii_part}|")
    return {
        "byte_length": len(raw),
        "line_count": len(lines),
        "dump": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "convert_radix":
            res = convert_radix(
                value=args["value"],
                from_base=args.get("from_base"),
                to_base=args.get("to_base"),
                byte_width=args.get("byte_width"),
            )
        elif tool_name == "encode_decode_bytes":
            res = encode_decode_bytes(
                data=args["data"],
                codec=str(args["codec"]),
                mode=str(args["mode"]),
                input_encoding=str(args.get("input_encoding", "utf-8")),
            )
        elif tool_name == "varint_codec":
            res = varint_codec(
                mode=str(args["mode"]),
                encoding=str(args["encoding"]),
                value=args.get("value"),
                hex_bytes=args.get("hex_bytes"),
            )
        elif tool_name == "inspect_bitmask":
            res = inspect_bitmask(
                value=args["value"],
                bit_width=int(args.get("bit_width", 8)),
                flags=args.get("flags"),
            )
        elif tool_name == "format_hex_dump":
            res = format_hex_dump(
                data=args["data"],
                input_encoding=str(args.get("input_encoding", "utf-8")),
                bytes_per_line=int(args.get("bytes_per_line", 16)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-radix & binary codec")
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
