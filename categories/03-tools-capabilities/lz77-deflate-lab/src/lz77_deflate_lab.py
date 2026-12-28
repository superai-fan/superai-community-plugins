"""Pure-Python LZ77 sliding-window compressor, decompressor, and analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import Any, Sequence

PLUGIN_ID = "superai-lz77-deflate-lab"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compress_lz77",
        "description": "Encode text into LZ77 (offset, length, next) tokens.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "window_size": {"type": "integer", "default": 256},
                "lookahead_size": {"type": "integer", "default": 64},
            },
            "required": ["text"],
        },
    },
    {
        "name": "decompress_lz77",
        "description": "Decode LZ77 (offset, length, next) tokens back into text.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "array"},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "verify_roundtrip",
        "description": "Compress and decompress input text and verify exact equality.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "window_size": {"type": "integer", "default": 256},
                "lookahead_size": {"type": "integer", "default": 64},
            },
            "required": ["text"],
        },
    },
    {
        "name": "analyze_tokens",
        "description": "Inspect LZ77 match-length histogram, offset stats, and copy share.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "window_size": {"type": "integer", "default": 256},
                "lookahead_size": {"type": "integer", "default": 64},
            },
            "required": ["text"],
        },
    },
    {
        "name": "sweep_windows",
        "description": "Compare token counts and compression ratios across window sizes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "windows": {"type": "array", "default": [8, 16, 32, 64, 256]},
                "lookahead_size": {"type": "integer", "default": 64},
            },
            "required": ["text"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _validate_int_range(val: Any, label: str, lo: int, hi: int) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or not (lo <= val <= hi):
        raise ValueError(f"{label} must be an integer between {lo} and {hi}")
    return val


def _encode_lz77(text: str, window_size: int = 256, lookahead_size: int = 64) -> list[list[Any]]:
    n = len(text)
    tokens: list[list[Any]] = []
    pos = 0
    while pos < n:
        search_start = max(0, pos - window_size)
        best_offset = 0
        best_length = 0
        max_len = min(lookahead_size, n - pos)

        # Search backwards for longest match (supports overlapping copies like RLE)
        for start in range(pos - 1, search_start - 1, -1):
            length = 0
            while length < max_len and text[start + length] == text[pos + length]:
                length += 1
            if length > best_length:
                best_length = length
                best_offset = pos - start
                if best_length == max_len:
                    break

        next_idx = pos + best_length
        next_char: str | None = text[next_idx] if next_idx < n else None
        tokens.append([best_offset, best_length, next_char])
        pos = next_idx + (1 if next_char is not None else 0)
    return tokens


def _decode_lz77(tokens: Sequence[Any]) -> str:
    out: list[str] = []
    for idx, tok in enumerate(tokens):
        if isinstance(tok, dict):
            offset = tok.get("offset")
            length = tok.get("length")
            nxt = tok.get("next")
        elif isinstance(tok, (list, tuple)) and len(tok) == 3:
            offset, length, nxt = tok
        else:
            raise ValueError(f"token[{idx}] must be [offset, length, next] or object")

        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError(f"token[{idx}].offset must be a non-negative integer")
        if isinstance(length, bool) or not isinstance(length, int) or length < 0:
            raise ValueError(f"token[{idx}].length must be a non-negative integer")
        if length > 0:
            if offset == 0 or offset > len(out):
                raise ValueError(f"token[{idx}] invalid back-reference offset={offset} at len={len(out)}")
            start = len(out) - offset
            for step in range(length):
                out.append(out[start + step])
        if nxt is not None:
            if not isinstance(nxt, str) or len(nxt) != 1:
                raise ValueError(f"token[{idx}].next must be a single character or null")
            out.append(nxt)
    return "".join(out)


def _estimated_bytes(tokens: Sequence[Sequence[Any]]) -> int:
    # Compact conceptual framing: literal = 2 bytes (flag+char), back-ref = 3 bytes (offset+len) + optional 1 byte
    total = 0
    for offset, length, nxt in tokens:
        if length == 0:
            total += 2 if nxt is not None else 0
        else:
            total += 3 + (1 if nxt is not None else 0)
    return total


def _token_stats(text: str, tokens: Sequence[Sequence[Any]]) -> dict[str, Any]:
    match_lengths = [t[1] for t in tokens if t[1] > 0]
    offsets = [t[0] for t in tokens if t[1] > 0]
    literal_tokens = sum(1 for t in tokens if t[1] == 0)
    matched_chars = sum(match_lengths)
    orig_len = len(text)
    hist = Counter(match_lengths)
    est_bytes = _estimated_bytes(tokens)
    orig_bytes = len(text.encode("utf-8"))
    return {
        "original_chars": orig_len,
        "original_bytes": orig_bytes,
        "token_count": len(tokens),
        "literal_tokens": literal_tokens,
        "backref_tokens": len(match_lengths),
        "matched_chars": matched_chars,
        "matched_char_share": round(matched_chars / orig_len, 6) if orig_len else 0.0,
        "avg_match_length": round(sum(match_lengths) / len(match_lengths), 4) if match_lengths else 0.0,
        "max_match_length": max(match_lengths) if match_lengths else 0,
        "max_offset_used": max(offsets) if offsets else 0,
        "estimated_encoded_bytes": est_bytes,
        "compression_ratio": round(orig_bytes / est_bytes, 4) if est_bytes > 0 else 1.0,
        "token_ratio": round(orig_len / len(tokens), 4) if tokens else 1.0,
        "match_length_histogram": {str(k): hist[k] for k in sorted(hist)},
    }


def _tool_compress(args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    win = _validate_int_range(args.get("window_size", 256), "window_size", 1, 65536)
    look = _validate_int_range(args.get("lookahead_size", 64), "lookahead_size", 1, 4096)
    tokens = _encode_lz77(text, window_size=win, lookahead_size=look)
    stats = _token_stats(text, tokens)
    return {
        "window_size": win,
        "lookahead_size": look,
        "token_count": len(tokens),
        "tokens": tokens,
        "original_bytes": stats["original_bytes"],
        "estimated_encoded_bytes": stats["estimated_encoded_bytes"],
        "compression_ratio": stats["compression_ratio"],
    }


def _tool_decompress(args: dict[str, Any]) -> dict[str, Any]:
    tokens = args.get("tokens")
    if not isinstance(tokens, list):
        raise ValueError("tokens must be a list of [offset, length, next] tuples")
    decoded = _decode_lz77(tokens)
    return {
        "token_count": len(tokens),
        "decoded_length": len(decoded),
        "text": decoded,
    }


def _tool_verify(args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    win = _validate_int_range(args.get("window_size", 256), "window_size", 1, 65536)
    look = _validate_int_range(args.get("lookahead_size", 64), "lookahead_size", 1, 4096)
    tokens = _encode_lz77(text, window_size=win, lookahead_size=look)
    decoded = _decode_lz77(tokens)
    stats = _token_stats(text, tokens)
    return {
        "exact_match": decoded == text,
        "original_chars": stats["original_chars"],
        "decoded_chars": len(decoded),
        "token_count": stats["token_count"],
        "compression_ratio": stats["compression_ratio"],
        "estimated_encoded_bytes": stats["estimated_encoded_bytes"],
    }


def _tool_analyze(args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    win = _validate_int_range(args.get("window_size", 256), "window_size", 1, 65536)
    look = _validate_int_range(args.get("lookahead_size", 64), "lookahead_size", 1, 4096)
    tokens = _encode_lz77(text, window_size=win, lookahead_size=look)
    res = _token_stats(text, tokens)
    res["window_size"] = win
    res["lookahead_size"] = look
    return res


def _tool_sweep(args: dict[str, Any]) -> dict[str, Any]:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    raw_windows = args.get("windows", [8, 16, 32, 64, 256])
    if not isinstance(raw_windows, list) or not raw_windows:
        raise ValueError("windows must be a non-empty list of integers")
    look = _validate_int_range(args.get("lookahead_size", 64), "lookahead_size", 1, 4096)
    rows: list[dict[str, Any]] = []
    for w in raw_windows:
        win = _validate_int_range(w, "windows[]", 1, 65536)
        tokens = _encode_lz77(text, window_size=win, lookahead_size=look)
        stats = _token_stats(text, tokens)
        rows.append(
            {
                "window_size": win,
                "token_count": stats["token_count"],
                "backref_tokens": stats["backref_tokens"],
                "matched_char_share": stats["matched_char_share"],
                "estimated_encoded_bytes": stats["estimated_encoded_bytes"],
                "compression_ratio": stats["compression_ratio"],
            }
        )
    best = max(rows, key=lambda r: (r["compression_ratio"], -r["window_size"]))
    return {
        "original_chars": len(text),
        "best_window_size": best["window_size"],
        "best_compression_ratio": best["compression_ratio"],
        "results": rows,
    }


_DISPATCH = {
    "compress_lz77": _tool_compress,
    "decompress_lz77": _tool_decompress,
    "verify_roundtrip": _tool_verify,
    "analyze_tokens": _tool_analyze,
    "sweep_windows": _tool_sweep,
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
    parser = argparse.ArgumentParser(prog="lz77_deflate_lab")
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
