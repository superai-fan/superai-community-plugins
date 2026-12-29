"""Pure-stdlib lossless codecs: RLE, MTF, BWT, and canonical Huffman."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-rle-huffman-codec"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rle_codec",
        "description": "Encode or decode text using lossless Run-Length Encoding pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["encode", "decode"]},
                "text": {"type": "string"},
                "runs": {"type": "array"},
            },
            "required": ["mode"],
        },
    },
    {
        "name": "mtf_codec",
        "description": "Apply forward or inverse Move-To-Front transform over UTF-8 bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["encode", "decode"]},
                "text": {"type": "string"},
                "indices": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["mode"],
        },
    },
    {
        "name": "bwt_codec",
        "description": "Compute forward or inverse Burrows-Wheeler Transform with primary index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["encode", "decode"]},
                "text": {"type": "string"},
                "transformed": {"type": "string"},
                "primary_index": {"type": "integer"},
            },
            "required": ["mode"],
        },
    },
    {
        "name": "huffman_codec",
        "description": "Encode or decode text using canonical Huffman coding with entropy diagnostics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["encode", "decode"]},
                "text": {"type": "string"},
                "bitstring": {"type": "string"},
                "codebook": {"type": "object"},
            },
            "required": ["mode"],
        },
    },
    {
        "name": "compare_pipeline",
        "description": "Compare RLE, BWT+MTF+RLE, and canonical Huffman against Shannon entropy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
]


def _count_runs(seq: str | list[Any]) -> int:
    if not seq:
        return 0
    runs = 1
    for i in range(1, len(seq)):
        if seq[i] != seq[i - 1]:
            runs += 1
    return runs


def _shannon_entropy(seq: str | bytes) -> float:
    n = len(seq)
    if n == 0:
        return 0.0
    counts = Counter(seq)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def rle_codec(mode: str, text: str | None = None, runs: list[Any] | None = None) -> dict[str, Any]:
    """Encode or decode Run-Length Encoding."""
    if mode == "encode":
        if not isinstance(text, str):
            raise ValueError("text (string) is required for encode")
        if not text:
            return {"mode": "encode", "original_length": 0, "run_count": 0, "runs": [], "compact": ""}
        out_runs: list[list[Any]] = []
        cur_ch = text[0]
        cnt = 1
        for ch in text[1:]:
            if ch == cur_ch:
                cnt += 1
            else:
                out_runs.append([cur_ch, cnt])
                cur_ch = ch
                cnt = 1
        out_runs.append([cur_ch, cnt])
        compact = "".join(f"{c}{n}" if n > 1 else c for c, n in out_runs)
        return {
            "mode": "encode",
            "original_length": len(text),
            "run_count": len(out_runs),
            "ratio_vs_chars": round((len(out_runs) * 2) / len(text), 4),
            "runs": out_runs,
            "compact": compact,
        }
    if mode == "decode":
        if not isinstance(runs, list):
            raise ValueError("runs (list of [symbol, count]) is required for decode")
        parts: list[str] = []
        for idx, entry in enumerate(runs):
            if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                raise ValueError(f"Invalid run entry at index {idx}: {entry!r}")
            sym, cnt = str(entry[0]), int(entry[1])
            if cnt < 0:
                raise ValueError(f"Negative run count at index {idx}")
            parts.append(sym * cnt)
        return {"mode": "decode", "text": "".join(parts)}
    raise ValueError("mode must be 'encode' or 'decode'")


def mtf_codec(mode: str, text: str | None = None, indices: list[int] | None = None) -> dict[str, Any]:
    """Forward or inverse Move-To-Front transform over the 256-byte alphabet."""
    alphabet = list(range(256))
    if mode == "encode":
        if not isinstance(text, str):
            raise ValueError("text (string) is required for encode")
        raw = text.encode("utf-8")
        out: list[int] = []
        for b in raw:
            pos = alphabet.index(b)
            out.append(pos)
            alphabet.pop(pos)
            alphabet.insert(0, b)
        zero_count = sum(1 for x in out if x == 0)
        return {
            "mode": "encode",
            "byte_length": len(raw),
            "zero_count": zero_count,
            "zero_ratio": round(zero_count / len(out), 4) if out else 0.0,
            "indices": out,
        }
    if mode == "decode":
        if not isinstance(indices, list):
            raise ValueError("indices (list of ints 0..255) is required for decode")
        buf = bytearray()
        for idx_val in indices:
            pos = int(idx_val)
            if not (0 <= pos < 256):
                raise ValueError(f"MTF index out of range: {pos}")
            b = alphabet.pop(pos)
            alphabet.insert(0, b)
            buf.append(b)
        return {"mode": "decode", "hex": buf.hex(), "text": buf.decode("utf-8", errors="replace")}
    raise ValueError("mode must be 'encode' or 'decode'")


def bwt_codec(
    mode: str,
    text: str | None = None,
    transformed: str | None = None,
    primary_index: int | None = None,
) -> dict[str, Any]:
    """Forward or inverse Burrows-Wheeler Transform."""
    if mode == "encode":
        if not isinstance(text, str):
            raise ValueError("text (string) is required for encode")
        if len(text) > 2000:
            raise ValueError("BWT input length exceeds safe limit (2000 chars)")
        if not text:
            return {"mode": "encode", "transformed": "", "primary_index": 0, "runs_before": 0, "runs_after": 0}
        n = len(text)
        rotations = sorted((text[i:] + text[:i], i) for i in range(n))
        last_col = "".join(rot[0][-1] for rot in rotations)
        prim = next(idx for idx, (_, orig_i) in enumerate(rotations) if orig_i == 0)
        return {
            "mode": "encode",
            "length": n,
            "transformed": last_col,
            "primary_index": prim,
            "runs_before": _count_runs(text),
            "runs_after": _count_runs(last_col),
        }
    if mode == "decode":
        if not isinstance(transformed, str) or primary_index is None:
            raise ValueError("transformed (string) and primary_index (int) are required for decode")
        n = len(transformed)
        if n == 0:
            return {"mode": "decode", "text": ""}
        if not (0 <= primary_index < n):
            raise ValueError("primary_index out of range")
        # O(n log n) LF-mapping reconstruction
        first_col = sorted((ch, idx) for idx, ch in enumerate(transformed))
        next_row = [orig_idx for _, orig_idx in first_col]
        out_chars: list[str] = []
        row = primary_index
        for _ in range(n):
            row = next_row[row]
            out_chars.append(transformed[row])
        return {"mode": "decode", "text": "".join(out_chars)}
    raise ValueError("mode must be 'encode' or 'decode'")


def _build_canonical_codebook(text: str) -> dict[str, str]:
    counts = Counter(text)
    if len(counts) == 1:
        only_sym = next(iter(counts.keys()))
        return {only_sym: "0"}
    heap: list[tuple[int, int, Any]] = []
    uid = 0
    for sym, freq in sorted(counts.items()):
        heap.append((freq, uid, sym))
        uid += 1
    heapq.heapify(heap)
    while len(heap) > 1:
        f1, _, left = heapq.heappop(heap)
        f2, _, right = heapq.heappop(heap)
        heapq.heappush(heap, (f1 + f2, uid, (left, right)))
        uid += 1
    root = heap[0][2]
    lengths: dict[str, int] = {}

    def walk(node: Any, depth: int) -> None:
        if isinstance(node, tuple):
            walk(node[0], depth + 1)
            walk(node[1], depth + 1)
        else:
            lengths[node] = depth

    walk(root, 0)
    ordered = sorted(lengths.items(), key=lambda kv: (kv[1], kv[0]))
    codebook: dict[str, str] = {}
    code = 0
    prev_len = 0
    for sym, length in ordered:
        if length > prev_len:
            code <<= (length - prev_len)
            prev_len = length
        codebook[sym] = format(code, f"0{length}b")
        code += 1
    return codebook


def huffman_codec(
    mode: str,
    text: str | None = None,
    bitstring: str | None = None,
    codebook: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Encode or decode text using canonical Huffman prefix-free codes."""
    if mode == "encode":
        if not isinstance(text, str):
            raise ValueError("text (string) is required for encode")
        if not text:
            return {"mode": "encode", "original_bits": 0, "encoded_bits": 0, "bitstring": "", "codebook": {}}
        cb = _build_canonical_codebook(text)
        bits = "".join(cb[ch] for ch in text)
        pad = (8 - (len(bits) % 8)) % 8
        padded = bits + ("0" * pad)
        packed_hex = int(padded, 2).to_bytes(len(padded) // 8, "big").hex() if padded else ""
        entropy = _shannon_entropy(text)
        avg_bits = len(bits) / len(text)
        return {
            "mode": "encode",
            "symbol_count": len(text),
            "unique_symbols": len(cb),
            "original_utf8_bits": len(text.encode("utf-8")) * 8,
            "encoded_bits": len(bits),
            "padding_bits": pad,
            "entropy_bits_per_symbol": round(entropy, 4),
            "avg_bits_per_symbol": round(avg_bits, 4),
            "redundancy_bits_per_symbol": round(max(0.0, avg_bits - entropy), 4),
            "codebook": cb,
            "bitstring": bits,
            "packed_hex": packed_hex,
        }
    if mode == "decode":
        if not isinstance(bitstring, str) or not isinstance(codebook, dict) or not codebook:
            raise ValueError("bitstring and codebook are required for decode")
        inv = {str(code): str(sym) for sym, code in codebook.items()}
        out: list[str] = []
        buf = ""
        for bit in bitstring:
            if bit not in ("0", "1"):
                raise ValueError(f"Invalid bit character: {bit!r}")
            buf += bit
            if buf in inv:
                out.append(inv[buf])
                buf = ""
        if buf:
            raise ValueError(f"Trailing undecoded bits: {buf!r}")
        return {"mode": "decode", "text": "".join(out)}
    raise ValueError("mode must be 'encode' or 'decode'")


def compare_pipeline(text: str) -> dict[str, Any]:
    """Compare RLE, BWT+MTF+RLE, and canonical Huffman vs Shannon entropy."""
    if not isinstance(text, str) or not text:
        raise ValueError("text must be a non-empty string")
    raw_bytes = len(text.encode("utf-8"))
    entropy_b = _shannon_entropy(text)
    huff = huffman_codec("encode", text=text)
    rle = rle_codec("encode", text=text)
    bwt = bwt_codec("encode", text=text)
    mtf = mtf_codec("encode", text=bwt["transformed"])
    bwt_rle_runs = _count_runs(mtf["indices"])
    return {
        "char_length": len(text),
        "utf8_bytes": raw_bytes,
        "entropy_bits_per_char": round(entropy_b, 4),
        "entropy_lower_bound_bytes": math.ceil((entropy_b * len(text)) / 8.0),
        "rle_runs": rle["run_count"],
        "bwt_runs_after": bwt["runs_after"],
        "bwt_mtf_zero_ratio": mtf["zero_ratio"],
        "bwt_mtf_runs": bwt_rle_runs,
        "huffman_encoded_bytes": math.ceil(huff["encoded_bits"] / 8.0),
        "huffman_avg_bits": huff["avg_bits_per_symbol"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "rle_codec":
            res = rle_codec(mode=str(args["mode"]), text=args.get("text"), runs=args.get("runs"))
        elif tool_name == "mtf_codec":
            res = mtf_codec(mode=str(args["mode"]), text=args.get("text"), indices=args.get("indices"))
        elif tool_name == "bwt_codec":
            res = bwt_codec(
                mode=str(args["mode"]),
                text=args.get("text"),
                transformed=args.get("transformed"),
                primary_index=int(args["primary_index"]) if args.get("primary_index") is not None else None,
            )
        elif tool_name == "huffman_codec":
            res = huffman_codec(
                mode=str(args["mode"]),
                text=args.get("text"),
                bitstring=args.get("bitstring"),
                codebook=args.get("codebook"),
            )
        elif tool_name == "compare_pipeline":
            res = compare_pipeline(text=args["text"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RLE, MTF, BWT & Huffman codec")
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
