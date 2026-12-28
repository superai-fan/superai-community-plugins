"""Pure-Python integer arithmetic coder and rANS-lite entropy coder."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from typing import Any, Sequence

PLUGIN_ID = "superai-huffman-arith-lab"

# 32-bit integer arithmetic coding constants
_BITS = 32
_FULL = 1 << _BITS
_HALF = _FULL >> 1
_QUARTER = _HALF >> 1
_THREE_QUARTER = _QUARTER * 3
_MASK = _FULL - 1

# rANS-lite constants (12-bit probability scale, byte-renormalized)
_RANS_SCALE_BITS = 12
_RANS_SCALE = 1 << _RANS_SCALE_BITS
_RANS_L = 1 << 16

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "arith_encode",
        "description": "Encode text using a 32-bit integer arithmetic coder.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "arith_decode",
        "description": "Decode an arithmetic bitstream using the frequency table and symbol count.",
        "input_schema": {
            "type": "object",
            "properties": {
                "bits": {"type": "string"},
                "freqs": {"type": "object"},
                "length": {"type": "integer", "minimum": 0},
            },
            "required": ["bits", "freqs", "length"],
        },
    },
    {
        "name": "rans_roundtrip",
        "description": "Encode and decode text using byte-aligned rANS-lite and report efficiency.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compare_coders",
        "description": "Compare Shannon entropy, fixed-width baseline, arithmetic coding, and rANS-lite.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _shannon_entropy(text: str) -> float:
    n = len(text)
    if n == 0:
        return 0.0
    counts = Counter(text)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _build_cum_table(freqs: dict[str, int]) -> tuple[list[str], dict[str, tuple[int, int]], int]:
    syms = sorted(freqs.keys())
    cum: dict[str, tuple[int, int]] = {}
    total = 0
    for s in syms:
        f = freqs[s]
        if isinstance(f, bool) or not isinstance(f, int) or f <= 0:
            raise ValueError(f"frequency for symbol {s!r} must be a positive integer")
        cum[s] = (total, total + f)
        total += f
    return syms, cum, total


def _arith_encode_str(text: str) -> tuple[str, dict[str, int]]:
    if not text:
        return "", {}
    counts = dict(sorted(Counter(text).items()))
    _, cum, total = _build_cum_table(counts)

    low = 0
    high = _MASK
    pending = 0
    out_bits: list[str] = []

    def _emit(bit: int) -> None:
        nonlocal pending
        out_bits.append(str(bit))
        opp = "0" if bit == 1 else "1"
        while pending > 0:
            out_bits.append(opp)
            pending -= 1

    for ch in text:
        span = high - low + 1
        sym_lo, sym_hi = cum[ch]
        high = low + (span * sym_hi) // total - 1
        low = low + (span * sym_lo) // total
        while True:
            if high < _HALF:
                _emit(0)
            elif low >= _HALF:
                _emit(1)
                low -= _HALF
                high -= _HALF
            elif low >= _QUARTER and high < _THREE_QUARTER:
                pending += 1
                low -= _QUARTER
                high -= _QUARTER
            else:
                break
            low = (low << 1) & _MASK
            high = ((high << 1) | 1) & _MASK

    pending += 1
    _emit(0 if low < _QUARTER else 1)
    return "".join(out_bits), counts


def _arith_decode_str(bits: str, freqs: dict[str, int], length: int) -> str:
    if length == 0:
        return ""
    if not bits or any(b not in {"0", "1"} for b in bits):
        raise ValueError("bits must be a binary string of '0' and '1'")
    syms, cum, total = _build_cum_table(freqs)
    if total == 0:
        raise ValueError("frequency table cannot be empty")
    if total >= _QUARTER:
        raise ValueError("frequency total too large for 32-bit arithmetic coder")

    bit_pos = 0

    def _read_bit() -> int:
        nonlocal bit_pos
        if bit_pos < len(bits):
            b = 1 if bits[bit_pos] == "1" else 0
            bit_pos += 1
            return b
        return 0

    low = 0
    high = _MASK
    code = 0
    for _ in range(_BITS):
        code = ((code << 1) | _read_bit()) & _MASK

    out: list[str] = []
    for _ in range(length):
        span = high - low + 1
        scaled = ((code - low + 1) * total - 1) // span
        # Binary/linear lookup in sorted cumulative table
        found = syms[-1]
        for s in syms:
            s_lo, s_hi = cum[s]
            if s_lo <= scaled < s_hi:
                found = s
                break
        sym_lo, sym_hi = cum[found]
        high = low + (span * sym_hi) // total - 1
        low = low + (span * sym_lo) // total
        out.append(found)
        while True:
            if high < _HALF:
                pass
            elif low >= _HALF:
                low -= _HALF
                high -= _HALF
                code -= _HALF
            elif low >= _QUARTER and high < _THREE_QUARTER:
                low -= _QUARTER
                high -= _QUARTER
                code -= _QUARTER
            else:
                break
            low = (low << 1) & _MASK
            high = ((high << 1) | 1) & _MASK
            code = ((code << 1) | _read_bit()) & _MASK
    return "".join(out)


def _normalize_rans_freqs(counts: dict[str, int]) -> tuple[list[str], dict[str, tuple[int, int]]]:
    syms = sorted(counts.keys())
    raw_total = sum(counts.values())
    if len(syms) > _RANS_SCALE:
        raise ValueError("alphabet size exceeds rANS scale limit")
    scaled: dict[str, int] = {}
    for s in syms:
        scaled[s] = max(1, (counts[s] * _RANS_SCALE) // raw_total)
    diff = _RANS_SCALE - sum(scaled.values())
    # Adjust largest-frequency symbol(s) to hit exact _RANS_SCALE sum
    order = sorted(syms, key=lambda s: -counts[s])
    idx = 0
    while diff != 0:
        sym = order[idx % len(order)]
        if diff > 0:
            scaled[sym] += 1
            diff -= 1
        elif scaled[sym] > 1:
            scaled[sym] -= 1
            diff += 1
        idx += 1
    starts: dict[str, tuple[int, int]] = {}
    acc = 0
    for s in syms:
        starts[s] = (acc, scaled[s])
        acc += scaled[s]
    return syms, starts


def _rans_encode_decode(text: str) -> dict[str, Any]:
    if not text:
        return {
            "exact_match": True,
            "length": 0,
            "encoded_bytes": 0,
            "bits_per_symbol": 0.0,
            "shannon_entropy": 0.0,
            "overhead_bits_per_symbol": 0.0,
        }
    counts = dict(sorted(Counter(text).items()))
    syms, table = _normalize_rans_freqs(counts)

    # Encode in reverse symbol order
    state = _RANS_L
    out_bytes: list[int] = []
    for ch in reversed(text):
        start, freq = table[ch]
        x_max = ((_RANS_L >> _RANS_SCALE_BITS) << 8) * freq
        while state >= x_max:
            out_bytes.append(state & 0xFF)
            state >>= 8
        state = ((state // freq) << _RANS_SCALE_BITS) + (state % freq) + start

    # Flush 32-bit final state as 4 bytes (little endian)
    final_state = state
    total_bytes = len(out_bytes) + 4

    # Build slot -> symbol reverse lookup table
    slot_to_sym = [""] * _RANS_SCALE
    for s in syms:
        start, freq = table[s]
        for slot in range(start, start + freq):
            slot_to_sym[slot] = s

    # Decode forward
    dec_state = final_state
    buf = list(out_bytes)
    decoded: list[str] = []
    for _ in range(len(text)):
        slot = dec_state & (_RANS_SCALE - 1)
        ch = slot_to_sym[slot]
        start, freq = table[ch]
        dec_state = freq * (dec_state >> _RANS_SCALE_BITS) + slot - start
        while dec_state < _RANS_L and buf:
            dec_state = (dec_state << 8) | buf.pop()
        decoded.append(ch)

    rec = "".join(decoded)
    ent = _shannon_entropy(text)
    bps = (len(out_bytes) * 8.0 + 16.0) / len(text)
    return {
        "exact_match": rec == text,
        "length": len(text),
        "stream_bytes": len(out_bytes),
        "encoded_bytes": total_bytes,
        "bits_per_symbol": round(bps, 6),
        "shannon_entropy": round(ent, 6),
        "overhead_bits_per_symbol": round(bps - ent, 6),
        "alphabet_size": len(syms),
        "scale_bits": _RANS_SCALE_BITS,
    }


def _tool_arith_encode(args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    bits, freqs = _arith_encode_str(text)
    n = len(text)
    ent = _shannon_entropy(text)
    bps = (len(bits) / n) if n > 0 else 0.0
    return {
        "length": n,
        "alphabet_size": len(freqs),
        "freqs": freqs,
        "bits": bits,
        "bit_length": len(bits),
        "byte_length": (len(bits) + 7) // 8,
        "bits_per_symbol": round(bps, 6),
        "shannon_entropy": round(ent, 6),
        "overhead_bits_per_symbol": round(bps - ent, 6),
    }


def _tool_arith_decode(args: dict[str, Any]) -> dict[str, Any]:
    bits = args.get("bits")
    freqs = args.get("freqs")
    length = args.get("length")
    if not isinstance(bits, str):
        raise ValueError("bits must be a string")
    if not isinstance(freqs, dict):
        raise ValueError("freqs must be a dict mapping single char -> positive int")
    if isinstance(length, bool) or not isinstance(length, int) or length < 0:
        raise ValueError("length must be a non-negative integer")
    text = _arith_decode_str(bits, freqs, length)
    return {
        "length": len(text),
        "text": text,
    }


def _tool_rans_roundtrip(args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    return _rans_encode_decode(text)


def _tool_compare_coders(args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not text:
        return {"length": 0, "shannon_entropy": 0.0, "fixed_width_bps": 0.0, "arithmetic": {}, "rans": {}}
    n = len(text)
    alpha = len(set(text))
    fixed_bps = math.ceil(math.log2(alpha)) if alpha > 1 else 1.0
    ent = _shannon_entropy(text)
    bits, _ = _arith_encode_str(text)
    arith_bps = len(bits) / n
    rans_info = _rans_encode_decode(text)
    return {
        "length": n,
        "alphabet_size": alpha,
        "utf8_bytes": len(text.encode("utf-8")),
        "shannon_entropy_bps": round(ent, 6),
        "fixed_width_bps": round(float(fixed_bps), 6),
        "arithmetic": {
            "bit_length": len(bits),
            "bits_per_symbol": round(arith_bps, 6),
            "overhead_bps": round(arith_bps - ent, 6),
        },
        "rans": {
            "encoded_bytes": rans_info["encoded_bytes"],
            "bits_per_symbol": rans_info["bits_per_symbol"],
            "overhead_bps": rans_info["overhead_bits_per_symbol"],
            "exact_match": rans_info["exact_match"],
        },
    }


_DISPATCH = {
    "arith_encode": _tool_arith_encode,
    "arith_decode": _tool_arith_decode,
    "rans_roundtrip": _tool_rans_roundtrip,
    "compare_coders": _tool_compare_coders,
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
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="huffman_arith_lab")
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
