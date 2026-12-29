"""Pure-Python GF(256) Reed-Solomon and Hamming(7,4)/SECDED(8,4) FEC codec."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-reed-solomon-lite"

# Build GF(256) log/antilog tables with primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11d)
_GF_PRIM = 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= _GF_PRIM
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rs_encode",
        "description": "Encode text or byte list with GF(256) Reed-Solomon parity bytes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "data": {"type": "array", "description": "List of byte integers 0..255."},
                "nsym": {"type": "integer", "default": 6},
            },
        },
    },
    {
        "name": "rs_decode",
        "description": "Compute syndromes and correct GF(256) Reed-Solomon byte errors.",
        "input_schema": {
            "type": "object",
            "properties": {
                "codeword": {"type": "array"},
                "nsym": {"type": "integer", "default": 6},
            },
            "required": ["codeword"],
        },
    },
    {
        "name": "hamming_secded_encode",
        "description": "Encode 4-bit nibbles into Hamming(7,4) or SECDED(8,4) codewords.",
        "input_schema": {
            "type": "object",
            "properties": {
                "nibbles": {"type": "array", "description": "Integers 0..15."},
                "secded": {"type": "boolean", "default": True},
            },
            "required": ["nibbles"],
        },
    },
    {
        "name": "hamming_secded_decode",
        "description": "Decode Hamming(7,4)/SECDED(8,4) codewords, correcting 1-bit and detecting 2-bit errors.",
        "input_schema": {
            "type": "object",
            "properties": {
                "codewords": {"type": "array"},
                "secded": {"type": "boolean", "default": True},
            },
            "required": ["codewords"],
        },
    },
    {
        "name": "simulate_burst_error",
        "description": "Encode input, corrupt selected byte offsets, and verify RS error correction.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "data": {"type": "array"},
                "nsym": {"type": "integer", "default": 6},
                "corrupt_indices": {"type": "array"},
                "xor_mask": {"type": "integer", "default": 0xA5},
            },
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _gf_div(a: int, b: int) -> int:
    if b == 0:
        raise ZeroDivisionError("division by zero in GF(256)")
    if a == 0:
        return 0
    return _GF_EXP[(_GF_LOG[a] + 255 - _GF_LOG[b]) % 255]


def _gf_pow(x: int, power: int) -> int:
    return _GF_EXP[(_GF_LOG[x] * power) % 255]


def _gf_inv(x: int) -> int:
    if x == 0:
        raise ZeroDivisionError("zero has no inverse in GF(256)")
    return _GF_EXP[255 - _GF_LOG[x]]


def _poly_scale(p: list[int], x: int) -> list[int]:
    return [_gf_mul(c, x) for c in p]


def _poly_add(p: list[int], q: list[int]) -> list[int]:
    r = [0] * max(len(p), len(q))
    for i in range(len(p)):
        r[i + len(r) - len(p)] = p[i]
    for i in range(len(q)):
        r[i + len(r) - len(q)] ^= q[i]
    return r


def _poly_mul(p: list[int], q: list[int]) -> list[int]:
    r = [0] * (len(p) + len(q) - 1)
    for j in range(len(q)):
        for i in range(len(p)):
            r[i + j] ^= _gf_mul(p[i], q[j])
    return r


def _poly_eval(p: list[int], x: int) -> int:
    y = p[0]
    for coef in p[1:]:
        y = _gf_mul(y, x) ^ coef
    return y


def _rs_generator_poly(nsym: int) -> list[int]:
    g = [1]
    for i in range(nsym):
        g = _poly_mul(g, [1, _gf_pow(2, i)])
    return g


def _rs_encode_bytes(msg: list[int], nsym: int) -> list[int]:
    if len(msg) + nsym > 255:
        raise ValueError("total codeword length (data + nsym) cannot exceed 255 bytes")
    gen = _rs_generator_poly(nsym)
    out = list(msg) + [0] * nsym
    for i in range(len(msg)):
        coef = out[i]
        if coef != 0:
            for j in range(1, len(gen)):
                out[i + j] ^= _gf_mul(gen[j], coef)
    return list(msg) + out[len(msg) :]


def _rs_syndromes(cw: list[int], nsym: int) -> list[int]:
    return [_poly_eval(cw, _gf_pow(2, i)) for i in range(nsym)]


def _rs_find_error_locator(synd: list[int], nsym: int) -> list[int]:
    err_loc = [1]
    old_loc = [1]
    for i in range(nsym):
        delta = synd[i]
        for j in range(1, len(err_loc)):
            delta ^= _gf_mul(err_loc[-(j + 1)], synd[i - j])
        old_loc.append(0)
        if delta != 0:
            if len(old_loc) > len(err_loc):
                new_loc = _poly_scale(old_loc, delta)
                old_loc = _poly_scale(err_loc, _gf_inv(delta))
                err_loc = new_loc
            err_loc = _poly_add(err_loc, _poly_scale(old_loc, delta))
    while len(err_loc) > 1 and err_loc[0] == 0:
        err_loc.pop(0)
    errs = len(err_loc) - 1
    if errs * 2 > nsym:
        raise ValueError(f"too many errors to correct ({errs} > {nsym // 2})")
    return err_loc


def _rs_find_errors(err_loc: list[int], n: int) -> list[int]:
    errs = len(err_loc) - 1
    positions: list[int] = []
    rev_loc = list(reversed(err_loc))
    for i in range(n):
        if _poly_eval(rev_loc, _gf_pow(2, i)) == 0:
            positions.append(n - 1 - i)
    if len(positions) != errs:
        raise ValueError("uncorrectable error pattern (root count mismatch)")
    return sorted(positions)


def _rs_correct(cw: list[int], nsym: int) -> tuple[list[int], list[int], list[int]]:
    synd = _rs_syndromes(cw, nsym)
    if max(synd) == 0:
        return list(cw), synd, []
    err_loc = _rs_find_error_locator(synd, nsym)
    # Reverse err_loc for Chien root search convention
    err_pos = _rs_find_errors(err_loc, len(cw))
    # Compute error evaluator polynomial Omega(x) = [S(x) * Lambda(x)] mod x^nsym
    # Using Forney's formula with coefficient positions mapped cleanly:
    s_rev = list(reversed(synd))
    omega = _poly_mul(s_rev, err_loc)
    omega = omega[len(omega) - nsym :] if len(omega) >= nsym else omega

    # Error locations as X_j = alpha^(n - 1 - pos)
    x_vals = [_gf_pow(2, len(cw) - 1 - pos) for pos in err_pos]
    corrected = list(cw)
    # Formal derivative of err_loc (in GF(2^m), only odd powers survive)
    for pos, x_j in zip(err_pos, x_vals):
        x_inv = _gf_inv(x_j)
        # err_loc_prime(x_inv)
        err_loc_prime = 1
        for k_val in x_vals:
            if k_val != x_j:
                err_loc_prime = _gf_mul(err_loc_prime, 1 ^ _gf_mul(k_val, x_inv))
        if err_loc_prime == 0:
            raise ValueError("forney denominator is zero")
        # y_j = omega(x_inv) / prod_{k!=j}(1 + x_k * x_inv)  (x_j cancels in Lambda')
        y_j = _gf_div(_poly_eval(omega, x_inv), err_loc_prime)
        corrected[pos] ^= y_j

    verify_synd = _rs_syndromes(corrected, nsym)
    if max(verify_synd) != 0:
        raise ValueError("decoded codeword failed syndrome verification")
    return corrected, synd, err_pos


def _parse_input_bytes(args: dict[str, Any]) -> list[int]:
    if args.get("data") is not None:
        raw = args["data"]
        if not isinstance(raw, list):
            raise ValueError("data must be a list of integers 0..255")
        out: list[int] = []
        for i, b in enumerate(raw):
            if isinstance(b, bool) or not isinstance(b, int) or not (0 <= b <= 255):
                raise ValueError(f"data[{i}] must be an integer 0..255")
            out.append(b)
        return out
    if args.get("text") is not None:
        if not isinstance(args["text"], str):
            raise ValueError("text must be a string")
        return list(args["text"].encode("utf-8"))
    raise ValueError("provide either 'text' or 'data'")


def _hamming_encode_nibble(nibble: int, secded: bool = True) -> int:
    d1 = (nibble >> 3) & 1
    d2 = (nibble >> 2) & 1
    d3 = (nibble >> 1) & 1
    d4 = nibble & 1
    p1 = d1 ^ d2 ^ d4
    p2 = d1 ^ d3 ^ d4
    p3 = d2 ^ d3 ^ d4
    # 7-bit codeword: bit positions 1..7 -> [p1, p2, d1, p3, d2, d3, d4]
    bits7 = [p1, p2, d1, p3, d2, d3, d4]
    code = 0
    for idx, bit in enumerate(bits7):
        code |= bit << idx
    if secded:
        overall = sum(bits7) & 1
        code |= overall << 7
    return code


def _hamming_decode_word(word: int, secded: bool = True) -> dict[str, Any]:
    bits = [(word >> i) & 1 for i in range(8 if secded else 7)]
    s1 = bits[0] ^ bits[2] ^ bits[4] ^ bits[6]
    s2 = bits[1] ^ bits[2] ^ bits[5] ^ bits[6]
    s3 = bits[3] ^ bits[4] ^ bits[5] ^ bits[6]
    syndrome = s1 | (s2 << 1) | (s3 << 2)
    overall_parity = sum(bits) & 1 if secded else 0

    status = "clean"
    flipped_bit: int | None = None
    uncorrectable = False
    if syndrome == 0 and overall_parity == 0:
        status = "clean"
    elif secded and syndrome != 0 and overall_parity == 0:
        status = "double_error_detected"
        uncorrectable = True
    elif secded and syndrome == 0 and overall_parity == 1:
        status = "corrected_parity_bit"
        flipped_bit = 7
        bits[7] ^= 1
    else:
        status = "corrected_single_bit"
        flipped_bit = syndrome - 1
        bits[flipped_bit] ^= 1

    nibble = (bits[2] << 3) | (bits[4] << 2) | (bits[5] << 1) | bits[6]
    return {
        "input": word,
        "status": status,
        "syndrome": syndrome,
        "flipped_bit": flipped_bit,
        "uncorrectable": uncorrectable,
        "nibble": None if uncorrectable else nibble,
    }


def _tool_rs_encode(args: dict[str, Any]) -> dict[str, Any]:
    msg = _parse_input_bytes(args)
    nsym = args.get("nsym", 6)
    if isinstance(nsym, bool) or not isinstance(nsym, int) or nsym < 2 or nsym > 64:
        raise ValueError("nsym must be an integer between 2 and 64")
    cw = _rs_encode_bytes(msg, nsym)
    return {
        "data_length": len(msg),
        "nsym": nsym,
        "max_correctable_bytes": nsym // 2,
        "parity": cw[len(msg) :],
        "codeword": cw,
        "codeword_hex": bytes(cw).hex(),
    }


def _tool_rs_decode(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("codeword")
    nsym = args.get("nsym", 6)
    if not isinstance(raw, list) or len(raw) <= nsym:
        raise ValueError("codeword must be a list of bytes longer than nsym")
    if isinstance(nsym, bool) or not isinstance(nsym, int) or nsym < 2 or nsym > 64:
        raise ValueError("nsym must be an integer between 2 and 64")
    cw = []
    for i, b in enumerate(raw):
        if isinstance(b, bool) or not isinstance(b, int) or not (0 <= b <= 255):
            raise ValueError(f"codeword[{i}] must be 0..255")
        cw.append(b)
    corrected, synd, err_pos = _rs_correct(cw, nsym)
    msg_bytes = corrected[: len(corrected) - nsym]
    try:
        text = bytes(msg_bytes).decode("utf-8")
    except UnicodeDecodeError:
        text = None
    return {
        "nsym": nsym,
        "syndromes": synd,
        "errors_corrected": len(err_pos),
        "error_positions": err_pos,
        "data": msg_bytes,
        "text": text,
        "codeword": corrected,
    }


def _tool_hamming_encode(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("nibbles")
    secded = bool(args.get("secded", True))
    if not isinstance(raw, list) or not raw:
        raise ValueError("nibbles must be a non-empty list of integers 0..15")
    codewords = []
    for i, n in enumerate(raw):
        if isinstance(n, bool) or not isinstance(n, int) or not (0 <= n <= 15):
            raise ValueError(f"nibbles[{i}] must be an integer 0..15")
        codewords.append(_hamming_encode_nibble(n, secded=secded))
    return {
        "scheme": "SECDED(8,4)" if secded else "Hamming(7,4)",
        "count": len(codewords),
        "codewords": codewords,
        "binary": [format(c, "08b" if secded else "07b") for c in codewords],
    }


def _tool_hamming_decode(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("codewords")
    secded = bool(args.get("secded", True))
    max_val = 255 if secded else 127
    if not isinstance(raw, list) or not raw:
        raise ValueError("codewords must be a non-empty list of integers")
    details = []
    for i, w in enumerate(raw):
        if isinstance(w, bool) or not isinstance(w, int) or not (0 <= w <= max_val):
            raise ValueError(f"codewords[{i}] must be 0..{max_val}")
        details.append(_hamming_decode_word(w, secded=secded))
    return {
        "scheme": "SECDED(8,4)" if secded else "Hamming(7,4)",
        "decoded_nibbles": [d["nibble"] for d in details],
        "corrected_count": sum(1 for d in details if "corrected" in d["status"]),
        "double_error_count": sum(1 for d in details if d["uncorrectable"]),
        "details": details,
    }


def _tool_simulate_burst(args: dict[str, Any]) -> dict[str, Any]:
    msg = _parse_input_bytes(args)
    nsym = args.get("nsym", 6)
    xor_mask = args.get("xor_mask", 0xA5)
    corrupt_indices = args.get("corrupt_indices", [])
    if isinstance(nsym, bool) or not isinstance(nsym, int) or nsym < 2 or nsym > 64:
        raise ValueError("nsym must be an integer between 2 and 64")
    if isinstance(xor_mask, bool) or not isinstance(xor_mask, int) or not (1 <= xor_mask <= 255):
        raise ValueError("xor_mask must be an integer 1..255")
    cw = _rs_encode_bytes(msg, nsym)
    corrupted = list(cw)
    if not isinstance(corrupt_indices, list):
        raise ValueError("corrupt_indices must be a list of integers")
    for idx in corrupt_indices:
        if isinstance(idx, bool) or not isinstance(idx, int) or not (0 <= idx < len(cw)):
            raise ValueError(f"corrupt index {idx} out of bounds [0, {len(cw) - 1}]")
        corrupted[idx] ^= xor_mask
    try:
        fixed, _, positions = _rs_correct(corrupted, nsym)
        recovered = fixed[: len(msg)] == msg
        return {
            "recovered": recovered,
            "injected_errors": len(set(corrupt_indices)),
            "max_correctable_bytes": nsym // 2,
            "error_positions_found": positions,
            "error": None,
        }
    except ValueError as exc:
        return {
            "recovered": False,
            "injected_errors": len(set(corrupt_indices)),
            "max_correctable_bytes": nsym // 2,
            "error_positions_found": [],
            "error": str(exc),
        }


_DISPATCH = {
    "rs_encode": _tool_rs_encode,
    "rs_decode": _tool_rs_decode,
    "hamming_secded_encode": _tool_hamming_encode,
    "hamming_secded_decode": _tool_hamming_decode,
    "simulate_burst_error": _tool_simulate_burst,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="reed_solomon_lite")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
