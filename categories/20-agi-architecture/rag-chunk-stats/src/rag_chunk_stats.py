"""RAG corpus chunk profiler: length percentiles, histogram, vocabulary TTR, language mix, and noise QA."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-rag-chunk-stats"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "profile_chunk_lengths",
        "description": "Compute token and character length percentiles, histogram bins, and outlier chunk IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "num_bins": {"type": "integer", "default": 5},
                "max_healthy_tokens": {"type": "integer", "default": 512},
                "min_healthy_tokens": {"type": "integer", "default": 20},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "profile_vocabulary",
        "description": "Measure unique vocabulary size, type-token ratio (TTR), hapax ratio, and top terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer", "default": 15},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "detect_language_mix",
        "description": "Estimate CJK, Latin, numeric, and symbol character ratios across a chunk corpus.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "find_noise_chunks",
        "description": "Detect empty, symbol-dominated, or low-diversity repetitive noise chunks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "min_alnum_ratio": {"type": "number", "default": 0.45},
                "min_ttr": {"type": "number", "default": 0.30},
            },
            "required": ["chunks"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.2 + punct * 0.35)))


def _normalize_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(chunks):
        if isinstance(raw, str):
            text = raw
            cid = f"c-{idx + 1}"
        elif isinstance(raw, dict):
            text = str(raw.get("text", ""))
            cid = str(raw.get("id", f"c-{idx + 1}"))
        else:
            raise ValueError(f"chunk at index {idx} must be a dict or string")
        out.append({"id": cid, "text": text, "chars": len(text), "tokens": _estimate_tokens(text)})
    return out


def _percentile(sorted_vals: list[int], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return round(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac, 2)


def _tokenize_terms(text: str) -> list[str]:
    low = text.lower()
    latin = re.findall(r"[a-z0-9]+", low)
    cjk = re.findall(r"[\u4e00-\u9fff]", low)
    return latin + cjk


def profile_chunk_lengths(
    chunks: list[dict[str, Any]],
    num_bins: int = 5,
    max_healthy_tokens: int = 512,
    min_healthy_tokens: int = 20,
) -> dict[str, Any]:
    """Compute token/char distribution percentiles, histogram, and outliers."""
    norm = _normalize_chunks(chunks)
    toks = sorted(c["tokens"] for c in norm)
    chars = sorted(c["chars"] for c in norm)
    bins_n = max(2, min(15, int(num_bins)))
    lo, hi = toks[0], toks[-1]
    span = max(1, hi - lo)
    step = span / bins_n
    counts = [0] * bins_n
    for v in toks:
        idx = min(bins_n - 1, int((v - lo) / step))
        counts[idx] += 1
    histogram = [
        {"range": f"{int(lo + i * step)}-{int(lo + (i + 1) * step)}", "count": counts[i]}
        for i in range(bins_n)
    ]

    oversized = [c["id"] for c in norm if c["tokens"] > int(max_healthy_tokens)]
    undersized = [c["id"] for c in norm if c["tokens"] < int(min_healthy_tokens)]
    return {
        "plugin_id": PLUGIN_ID,
        "chunk_count": len(norm),
        "total_tokens": sum(toks),
        "token_stats": {
            "min": toks[0],
            "p50": _percentile(toks, 0.50),
            "p90": _percentile(toks, 0.90),
            "p99": _percentile(toks, 0.99),
            "max": toks[-1],
            "mean": round(statistics.mean(toks), 2),
        },
        "char_stats": {
            "min": chars[0],
            "p50": _percentile(chars, 0.50),
            "max": chars[-1],
            "mean": round(statistics.mean(chars), 2),
        },
        "oversized_ids": oversized,
        "undersized_ids": undersized,
        "histogram": histogram,
    }


def profile_vocabulary(chunks: list[dict[str, Any]], top_n: int = 15) -> dict[str, Any]:
    """Compute vocabulary richness metrics (TTR, hapax legomena ratio) and top terms."""
    norm = _normalize_chunks(chunks)
    counter: Counter[str] = Counter()
    total_terms = 0
    for ch in norm:
        terms = _tokenize_terms(ch["text"])
        counter.update(terms)
        total_terms += len(terms)
    vocab_size = len(counter)
    hapax = sum(1 for v in counter.values() if v == 1)
    ttr = (vocab_size / total_terms) if total_terms > 0 else 0.0
    hapax_ratio = (hapax / vocab_size) if vocab_size > 0 else 0.0
    top_terms = [{"term": t, "count": cnt} for t, cnt in counter.most_common(max(1, int(top_n)))]
    return {
        "plugin_id": PLUGIN_ID,
        "total_terms": total_terms,
        "unique_vocab": vocab_size,
        "type_token_ratio": round(ttr, 4),
        "hapax_ratio": round(hapax_ratio, 4),
        "top_terms": top_terms,
    }


def detect_language_mix(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Estimate CJK, Latin, numeric, and symbol character shares."""
    norm = _normalize_chunks(chunks)
    joined = "\n".join(c["text"] for c in norm)
    non_ws = re.sub(r"\s+", "", joined)
    total = max(1, len(non_ws))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", non_ws))
    latin = len(re.findall(r"[A-Za-z]", non_ws))
    digits = len(re.findall(r"\d", non_ws))
    symbols = max(0, len(non_ws) - cjk - latin - digits)

    cjk_r = cjk / total
    lat_r = latin / total
    if cjk_r >= 0.2 and lat_r >= 0.2:
        dominant = "bilingual"
    elif cjk_r > lat_r:
        dominant = "cjk"
    elif lat_r > 0:
        dominant = "latin"
    else:
        dominant = "other"

    return {
        "plugin_id": PLUGIN_ID,
        "non_whitespace_chars": len(non_ws),
        "dominant_script": dominant,
        "ratios": {
            "cjk": round(cjk_r, 4),
            "latin": round(lat_r, 4),
            "digits": round(digits / total, 4),
            "symbols": round(symbols / total, 4),
        },
    }


def find_noise_chunks(
    chunks: list[dict[str, Any]],
    min_alnum_ratio: float = 0.45,
    min_ttr: float = 0.30,
) -> dict[str, Any]:
    """Flag empty, symbol-dominated, or highly repetitive low-value chunks."""
    norm = _normalize_chunks(chunks)
    flagged: list[dict[str, Any]] = []
    for ch in norm:
        text = ch["text"].strip()
        if not text:
            flagged.append({"id": ch["id"], "reason": "empty_chunk"})
            continue
        compact = re.sub(r"\s+", "", text)
        alnum = len(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]", compact))
        alnum_ratio = alnum / max(1, len(compact))
        if alnum_ratio < float(min_alnum_ratio):
            flagged.append({"id": ch["id"], "reason": "symbol_dominated", "alnum_ratio": round(alnum_ratio, 4)})
            continue
        terms = _tokenize_terms(text)
        if len(terms) >= 8:
            ttr = len(set(terms)) / len(terms)
            if ttr < float(min_ttr):
                flagged.append({"id": ch["id"], "reason": "repetitive_noise", "ttr": round(ttr, 4)})

    return {
        "plugin_id": PLUGIN_ID,
        "chunk_count": len(norm),
        "noise_count": len(flagged),
        "noise_ratio": round(len(flagged) / len(norm), 4),
        "noise_chunks": flagged,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "profile_chunk_lengths":
        return profile_chunk_lengths(
            chunks=args["chunks"],
            num_bins=int(args.get("num_bins", 5)),
            max_healthy_tokens=int(args.get("max_healthy_tokens", 512)),
            min_healthy_tokens=int(args.get("min_healthy_tokens", 20)),
        )
    if name == "profile_vocabulary":
        return profile_vocabulary(chunks=args["chunks"], top_n=int(args.get("top_n", 15)))
    if name == "detect_language_mix":
        return detect_language_mix(chunks=args["chunks"])
    if name == "find_noise_chunks":
        return find_noise_chunks(
            chunks=args["chunks"],
            min_alnum_ratio=float(args.get("min_alnum_ratio", 0.45)),
            min_ttr=float(args.get("min_ttr", 0.30)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Corpus Chunk Length & Vocabulary Profiler CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
