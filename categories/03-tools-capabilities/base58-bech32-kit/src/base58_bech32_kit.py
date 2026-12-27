"""Pure-stdlib Base58Check, Bech32/Bech32m, Luhn, Damm, mod-97, CRC32, and Adler32 toolkit."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zlib
from typing import Any

PLUGIN_ID = "superai-base58-bech32-kit"

_B58_ALPHA = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {ch: i for i, ch in enumerate(_B58_ALPHA)}
_BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_BECH32_MAP = {ch: i for i, ch in enumerate(_BECH32_CHARSET)}
_BECH32_CONST = 1
_BECH32M_CONST = 0x2BC830A3

_DAMM_TABLE: tuple[tuple[int, ...], ...] = (
    (0, 3, 1, 7, 5, 9, 8, 6, 4, 2),
    (7, 0, 9, 2, 1, 5, 4, 8, 6, 3),
    (4, 2, 0, 6, 8, 7, 1, 3, 5, 9),
    (1, 7, 5, 0, 9, 8, 3, 4, 2, 6),
    (6, 1, 2, 3, 0, 4, 5, 9, 7, 8),
    (3, 6, 7, 4, 2, 0, 9, 5, 8, 1),
    (5, 8, 6, 9, 7, 2, 0, 1, 3, 4),
    (8, 9, 4, 5, 3, 6, 2, 0, 1, 7),
    (9, 4, 3, 8, 6, 1, 7, 2, 0, 5),
    (2, 5, 8, 1, 4, 3, 6, 7, 9, 0),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "base58check_codec",
        "description": "Encode or decode Base58Check versioned payloads with 4-byte double-SHA-256 checksum.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["encode", "decode"]},
                "version_byte": {"type": "integer"},
                "hex_bytes": {"type": "string"},
                "encoded": {"type": "string"},
            },
            "required": ["mode"],
        },
    },
    {
        "name": "bech32_codec",
        "description": "Encode or decode Bech32 (BIP-173) or Bech32m (BIP-350) strings with polymod checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["encode", "decode"]},
                "hrp": {"type": "string"},
                "hex_bytes": {"type": "string"},
                "variant": {"type": "string", "enum": ["bech32", "bech32m"]},
                "encoded": {"type": "string"},
            },
            "required": ["mode"],
        },
    },
    {
        "name": "checksum_compute",
        "description": "Compute or verify luhn, damm, mod97, crc32, or adler32 checksums.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "algorithm": {"type": "string", "enum": ["luhn", "damm", "mod97", "crc32", "adler32"]},
                "data": {"type": "string"},
                "verify": {"type": "boolean"},
            },
            "required": ["algorithm", "data"],
        },
    },
    {
        "name": "diagnose_check_digit",
        "description": "Diagnose invalid Luhn or Damm numeric codes with substitution/transposition fixes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "algorithm": {"type": "string", "enum": ["luhn", "damm"]},
                "digits": {"type": "string"},
            },
            "required": ["algorithm", "digits"],
        },
    },
    {
        "name": "verify_encoding_batch",
        "description": "Validate a batch of Base58Check, Bech32/Bech32m, or Luhn strings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["base58check", "bech32", "luhn"]},
                "items": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["format", "items"],
        },
    },
]


def _b58_encode_raw(raw: bytes) -> str:
    leading = len(raw) - len(raw.lstrip(b"\x00"))
    num = int.from_bytes(raw, "big")
    out: list[str] = []
    while num > 0:
        num, rem = divmod(num, 58)
        out.append(_B58_ALPHA[rem])
    return ("1" * leading) + "".join(reversed(out))


def _b58_decode_raw(text: str) -> bytes:
    leading = len(text) - len(text.lstrip("1"))
    num = 0
    for ch in text:
        if ch not in _B58_MAP:
            raise ValueError(f"Invalid Base58 character: {ch!r}")
        num = num * 58 + _B58_MAP[ch]
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num > 0 else b""
    return (b"\x00" * leading) + body


def _double_sha256(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def base58check_codec(
    mode: str,
    version_byte: int = 0,
    hex_bytes: str | None = None,
    encoded: str | None = None,
) -> dict[str, Any]:
    """Encode or decode Base58Check versioned payloads."""
    if mode == "encode":
        if not (0 <= version_byte <= 255):
            raise ValueError("version_byte must be in 0..255")
        if hex_bytes is None:
            raise ValueError("hex_bytes is required for encode")
        payload = bytes.fromhex(hex_bytes.strip().replace(" ", ""))
        body = bytes([version_byte]) + payload
        chk = _double_sha256(body)[:4]
        return {
            "mode": "encode",
            "version_byte": version_byte,
            "checksum_hex": chk.hex(),
            "encoded": _b58_encode_raw(body + chk),
        }
    if mode == "decode":
        if not encoded:
            raise ValueError("encoded is required for decode")
        raw = _b58_decode_raw(encoded.strip())
        if len(raw) < 5:
            raise ValueError("Base58Check payload too short (< 5 bytes)")
        body, chk = raw[:-4], raw[-4:]
        expected = _double_sha256(body)[:4]
        if chk != expected:
            raise ValueError(f"Base58Check checksum mismatch: got {chk.hex()}, expected {expected.hex()}")
        return {
            "mode": "decode",
            "valid": True,
            "version_byte": body[0],
            "payload_hex": body[1:].hex(),
            "checksum_hex": chk.hex(),
        }
    raise ValueError("mode must be 'encode' or 'decode'")


def _bech32_polymod(values: list[int]) -> int:
    gen = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for v in values:
        b = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ v
        for i in range(5):
            chk ^= gen[i] if ((b >> i) & 1) else 0
    return chk


def _hrp_expand(hrp: str) -> list[int]:
    return [ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp]


def _convert_bits(data: bytes | list[int], from_bits: int, to_bits: int, pad: bool = True) -> list[int]:
    acc = 0
    bits = 0
    out: list[int] = []
    maxv = (1 << to_bits) - 1
    for val in data:
        if val < 0 or (val >> from_bits):
            raise ValueError("Value out of range for bit conversion")
        acc = (acc << from_bits) | val
        bits += from_bits
        while bits >= to_bits:
            bits -= to_bits
            out.append((acc >> bits) & maxv)
    if pad:
        if bits:
            out.append((acc << (to_bits - bits)) & maxv)
    elif bits >= from_bits or ((acc << (to_bits - bits)) & maxv):
        raise ValueError("Invalid non-zero padding bits")
    return out


def bech32_codec(
    mode: str,
    hrp: str | None = None,
    hex_bytes: str | None = None,
    variant: str = "bech32m",
    encoded: str | None = None,
) -> dict[str, Any]:
    """Encode or decode Bech32 / Bech32m strings."""
    if mode == "encode":
        if not hrp or not (1 <= len(hrp) <= 83) or any(ord(c) < 33 or ord(c) > 126 for c in hrp):
            raise ValueError("Invalid HRP (1..83 printable ASCII chars)")
        if variant not in ("bech32", "bech32m"):
            raise ValueError("variant must be 'bech32' or 'bech32m'")
        if hex_bytes is None:
            raise ValueError("hex_bytes is required for encode")
        hrp_low = hrp.lower()
        payload = bytes.fromhex(hex_bytes.strip().replace(" ", ""))
        data5 = _convert_bits(payload, 8, 5, pad=True)
        const = _BECH32M_CONST if variant == "bech32m" else _BECH32_CONST
        polymod = _bech32_polymod(_hrp_expand(hrp_low) + data5 + [0, 0, 0, 0, 0, 0]) ^ const
        chk = [(polymod >> 5 * (5 - i)) & 31 for i in range(6)]
        enc = hrp_low + "1" + "".join(_BECH32_CHARSET[d] for d in data5 + chk)
        return {"mode": "encode", "hrp": hrp_low, "variant": variant, "encoded": enc}

    if mode == "decode":
        if not encoded:
            raise ValueError("encoded is required for decode")
        raw = encoded.strip()
        if raw.lower() != raw and raw.upper() != raw:
            raise ValueError("Mixed-case Bech32 string is invalid")
        low = raw.lower()
        pos = low.rfind("1")
        if pos < 1 or pos + 7 > len(low):
            raise ValueError("Invalid Bech32 separator or length")
        hrp_out = low[:pos]
        data_part = low[pos + 1 :]
        if any(ch not in _BECH32_MAP for ch in data_part):
            raise ValueError("Invalid character in Bech32 data part")
        vals = [_BECH32_MAP[ch] for ch in data_part]
        pm = _bech32_polymod(_hrp_expand(hrp_out) + vals)
        if pm == _BECH32_CONST:
            det_variant = "bech32"
        elif pm == _BECH32M_CONST:
            det_variant = "bech32m"
        else:
            raise ValueError("Invalid Bech32/Bech32m polymod checksum")
        decoded_bytes = bytes(_convert_bits(vals[:-6], 5, 8, pad=False))
        return {"mode": "decode", "valid": True, "hrp": hrp_out, "variant": det_variant, "payload_hex": decoded_bytes.hex()}
    raise ValueError("mode must be 'encode' or 'decode'")


def _luhn_check_digit(digits: str) -> int:
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        d = int(ch)
        if idx % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - (total % 10)) % 10


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or len(digits) < 2:
        return False
    return _luhn_check_digit(digits[:-1]) == int(digits[-1])


def _damm_compute(digits: str) -> int:
    interim = 0
    for ch in digits:
        interim = _DAMM_TABLE[interim][int(ch)]
    return interim


def checksum_compute(algorithm: str, data: str, verify: bool = False) -> dict[str, Any]:
    """Compute or verify standard checksums and check digits."""
    if not isinstance(data, str) or not data:
        raise ValueError("data must be a non-empty string")
    if algorithm == "luhn":
        if not data.isdigit():
            raise ValueError("Luhn data must contain digits only")
        if verify:
            return {"algorithm": "luhn", "valid": _luhn_valid(data)}
        cd = _luhn_check_digit(data)
        return {"algorithm": "luhn", "check_digit": cd, "complete": f"{data}{cd}"}
    if algorithm == "damm":
        if not data.isdigit():
            raise ValueError("Damm data must contain digits only")
        val = _damm_compute(data)
        if verify:
            return {"algorithm": "damm", "valid": val == 0}
        return {"algorithm": "damm", "check_digit": val, "complete": f"{data}{val}"}
    if algorithm == "mod97":
        cleaned = data.replace(" ", "").upper()
        num_str = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in cleaned if ch.isalnum())
        if not num_str.isdigit():
            raise ValueError("mod97 input must be alphanumeric")
        if verify:
            return {"algorithm": "mod97", "valid": int(num_str) % 97 == 1}
        rem = int(num_str + "00") % 97
        cd = 98 - rem
        return {"algorithm": "mod97", "check_digits": f"{cd:02d}", "complete": f"{cleaned}{cd:02d}"}
    if algorithm == "crc32":
        crc = zlib.crc32(data.encode("utf-8")) & 0xFFFFFFFF
        return {"algorithm": "crc32", "decimal": crc, "hex": f"{crc:08x}"}
    if algorithm == "adler32":
        adler = zlib.adler32(data.encode("utf-8")) & 0xFFFFFFFF
        return {"algorithm": "adler32", "decimal": adler, "hex": f"{adler:08x}"}
    raise ValueError(f"Unsupported algorithm: {algorithm!r}")


def diagnose_check_digit(algorithm: str, digits: str) -> dict[str, Any]:
    """Diagnose an invalid Luhn or Damm numeric code and propose single-edit fixes."""
    if algorithm not in ("luhn", "damm"):
        raise ValueError("algorithm must be 'luhn' or 'damm'")
    if not digits.isdigit() or len(digits) < 2:
        raise ValueError("digits must be a numeric string of length >= 2")
    validator = _luhn_valid if algorithm == "luhn" else (lambda s: _damm_compute(s) == 0)
    if validator(digits):
        return {"algorithm": algorithm, "valid": True, "suggestions": []}

    transpositions: list[dict[str, Any]] = []
    for i in range(len(digits) - 1):
        if digits[i] != digits[i + 1]:
            cand = digits[:i] + digits[i + 1] + digits[i] + digits[i + 2 :]
            if validator(cand):
                transpositions.append({"kind": "transposition", "index": i, "candidate": cand})

    substitutions: list[dict[str, Any]] = []
    for i in range(len(digits)):
        for d in "0123456789":
            if d != digits[i]:
                cand = digits[:i] + d + digits[i + 1 :]
                if validator(cand):
                    substitutions.append({"kind": "substitution", "index": i, "from": digits[i], "to": d, "candidate": cand})

    return {
        "algorithm": algorithm,
        "valid": False,
        "transposition_fixes": transpositions,
        "substitution_fix_count": len(substitutions),
        "sample_substitutions": substitutions[:5],
    }


def verify_encoding_batch(fmt: str, items: list[str]) -> dict[str, Any]:
    """Validate a batch of Base58Check, Bech32/Bech32m, or Luhn items."""
    if fmt not in ("base58check", "bech32", "luhn"):
        raise ValueError("format must be 'base58check', 'bech32', or 'luhn'")
    if not isinstance(items, list):
        raise ValueError("items must be a list of strings")
    results: list[dict[str, Any]] = []
    valid_cnt = 0
    for item in items:
        s = str(item)
        try:
            if fmt == "base58check":
                base58check_codec("decode", encoded=s)
            elif fmt == "bech32":
                bech32_codec("decode", encoded=s)
            else:
                if not _luhn_valid(s):
                    raise ValueError("Invalid Luhn check digit")
            valid_cnt += 1
            results.append({"item": s, "valid": True})
        except ValueError as exc:
            results.append({"item": s, "valid": False, "error": str(exc)})
    return {"format": fmt, "total": len(items), "valid_count": valid_cnt, "invalid_count": len(items) - valid_cnt, "results": results}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "base58check_codec":
            res = base58check_codec(
                mode=str(args["mode"]),
                version_byte=int(args.get("version_byte", 0)),
                hex_bytes=args.get("hex_bytes"),
                encoded=args.get("encoded"),
            )
        elif tool_name == "bech32_codec":
            res = bech32_codec(
                mode=str(args["mode"]),
                hrp=args.get("hrp"),
                hex_bytes=args.get("hex_bytes"),
                variant=str(args.get("variant", "bech32m")),
                encoded=args.get("encoded"),
            )
        elif tool_name == "checksum_compute":
            res = checksum_compute(algorithm=str(args["algorithm"]), data=args["data"], verify=bool(args.get("verify", False)))
        elif tool_name == "diagnose_check_digit":
            res = diagnose_check_digit(algorithm=str(args["algorithm"]), digits=args["digits"])
        elif tool_name == "verify_encoding_batch":
            res = verify_encoding_batch(fmt=str(args["format"]), items=args["items"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Base58Check, Bech32 & checksum kit")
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
