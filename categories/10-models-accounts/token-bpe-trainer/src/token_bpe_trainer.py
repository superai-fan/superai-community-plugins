"""Offline pure-Python byte-level BPE tokenizer trainer, encoder, and decoder."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-token-bpe-trainer"
BASE_VOCAB_SIZE = 256
_WORD_SPLIT_RE = re.compile(r"\S+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "train_bpe",
        "description": "Train deterministic byte-level BPE merge rules from sample text corpora.",
        "inputSchema": {
            "type": "object",
            "required": ["corpus"],
            "properties": {
                "corpus": {"type": "array", "items": {"type": "string"}},
                "num_merges": {"type": "integer", "default": 32},
                "min_freq": {"type": "integer", "default": 2},
            },
        },
    },
    {
        "name": "encode_text",
        "description": "Encode text into token IDs using trained BPE merges and compute fertility/compression.",
        "inputSchema": {
            "type": "object",
            "required": ["model", "text"],
            "properties": {
                "model": {"type": "object"},
                "text": {"type": "string"},
                "include_pieces": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "decode_tokens",
        "description": "Decode a sequence of token IDs back into UTF-8 text using trained BPE merges.",
        "inputSchema": {
            "type": "object",
            "required": ["model", "token_ids"],
            "properties": {
                "model": {"type": "object"},
                "token_ids": {"type": "array", "items": {"type": "integer"}},
            },
        },
    },
    {
        "name": "compare_vocab_sizes",
        "description": "Train byte-level BPE at multiple merge budgets and compare compression and fertility.",
        "inputSchema": {
            "type": "object",
            "required": ["corpus", "merge_budgets"],
            "properties": {
                "corpus": {"type": "array", "items": {"type": "string"}},
                "eval_texts": {"type": "array", "items": {"type": "string"}},
                "merge_budgets": {"type": "array", "items": {"type": "integer"}},
                "min_freq": {"type": "integer", "default": 2},
            },
        },
    },
]


def _normalize_corpus(corpus: Any) -> list[str]:
    if isinstance(corpus, str):
        if not corpus:
            raise ValueError("'corpus' string must be non-empty.")
        return [corpus]
    if not isinstance(corpus, list) or not corpus:
        raise ValueError("'corpus' must be a non-empty array of strings.")
    docs: list[str] = []
    for idx, item in enumerate(corpus):
        if not isinstance(item, str):
            raise ValueError(f"Corpus entry at index {idx} must be a string.")
        if item:
            docs.append(item)
    if not docs:
        raise ValueError("'corpus' must contain at least one non-empty string.")
    return docs


def _count_pairs(sequences: list[list[int]]) -> Counter[tuple[int, int]]:
    counts: Counter[tuple[int, int]] = Counter()
    for seq in sequences:
        for i in range(len(seq) - 1):
            counts[(seq[i], seq[i + 1])] += 1
    return counts


def _apply_merge(seq: list[int], pair: tuple[int, int], new_id: int) -> list[int]:
    if len(seq) < 2:
        return seq
    a, b = pair
    out: list[int] = []
    i = 0
    n = len(seq)
    while i < n:
        if i + 1 < n and seq[i] == a and seq[i + 1] == b:
            out.append(new_id)
            i += 2
        else:
            out.append(seq[i])
            i += 1
    return out


def _build_vocab_bytes(merges: list[list[int]]) -> dict[int, bytes]:
    vocab: dict[int, bytes] = {i: bytes([i]) for i in range(BASE_VOCAB_SIZE)}
    for idx, pair in enumerate(merges):
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"Invalid merge entry at index {idx}: {pair}")
        left, right = int(pair[0]), int(pair[1])
        if left not in vocab or right not in vocab:
            raise ValueError(f"Merge entry {pair} references undefined token id.")
        vocab[BASE_VOCAB_SIZE + idx] = vocab[left] + vocab[right]
    return vocab


def _train_core(docs: list[str], num_merges: int, min_freq: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if num_merges < 0 or num_merges > 2048:
        raise ValueError("'num_merges' must be between 0 and 2048.")
    if min_freq < 2:
        raise ValueError("'min_freq' must be >= 2.")

    sequences = [list(doc.encode("utf-8")) for doc in docs]
    total_raw_bytes = sum(len(s) for s in sequences)
    merges: list[list[int]] = []
    merge_stats: list[dict[str, Any]] = []
    vocab: dict[int, bytes] = {i: bytes([i]) for i in range(BASE_VOCAB_SIZE)}

    for step in range(num_merges):
        counts = _count_pairs(sequences)
        if not counts:
            break
        best_pair, best_freq = min(counts.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
        if best_freq < min_freq:
            break
        new_id = BASE_VOCAB_SIZE + step
        sequences = [_apply_merge(seq, best_pair, new_id) for seq in sequences]
        merges.append([best_pair[0], best_pair[1]])
        vocab[new_id] = vocab[best_pair[0]] + vocab[best_pair[1]]
        preview = vocab[new_id].decode("utf-8", errors="replace")
        merge_stats.append(
            {
                "token_id": new_id,
                "pair": [best_pair[0], best_pair[1]],
                "frequency": best_freq,
                "piece_preview": preview,
            }
        )

    final_tokens = sum(len(s) for s in sequences)
    model = {
        "base_vocab_size": BASE_VOCAB_SIZE,
        "vocab_size": BASE_VOCAB_SIZE + len(merges),
        "merges": merges,
    }
    summary = {
        "model": model,
        "merges_learned": len(merges),
        "raw_bytes": total_raw_bytes,
        "encoded_tokens": final_tokens,
        "compression_ratio": round(total_raw_bytes / final_tokens, 4) if final_tokens else 1.0,
        "top_merges": merge_stats[:12],
    }
    return summary, merge_stats


def _parse_model(model: Any) -> tuple[list[list[int]], dict[int, bytes]]:
    if not isinstance(model, dict):
        raise ValueError("'model' must be a JSON object.")
    merges = model.get("merges")
    if not isinstance(merges, list):
        raise ValueError("'model.merges' must be an array of [left_id, right_id] pairs.")
    vocab = _build_vocab_bytes(merges)
    return merges, vocab


def _encode_sequence(text: str, merges: list[list[int]]) -> list[int]:
    seq = list(text.encode("utf-8"))
    if len(seq) < 2 or not merges:
        return seq
    rank = {(int(p[0]), int(p[1])): idx for idx, p in enumerate(merges)}
    while len(seq) >= 2:
        best_rank = None
        best_pair = None
        for i in range(len(seq) - 1):
            pair = (seq[i], seq[i + 1])
            r = rank.get(pair)
            if r is not None and (best_rank is None or r < best_rank):
                best_rank = r
                best_pair = pair
        if best_pair is None or best_rank is None:
            break
        seq = _apply_merge(seq, best_pair, BASE_VOCAB_SIZE + best_rank)
    return seq


def _measure_texts(texts: list[str], merges: list[list[int]]) -> dict[str, Any]:
    total_bytes = 0
    total_chars = 0
    total_words = 0
    total_tokens = 0
    for txt in texts:
        raw = txt.encode("utf-8")
        toks = _encode_sequence(txt, merges)
        total_bytes += len(raw)
        total_chars += len(txt)
        total_words += max(1, len(_WORD_SPLIT_RE.findall(txt))) if txt.strip() else 0
        total_tokens += len(toks)
    return {
        "total_bytes": total_bytes,
        "total_chars": total_chars,
        "total_words": total_words,
        "total_tokens": total_tokens,
        "compression_ratio": round(total_bytes / total_tokens, 4) if total_tokens else 1.0,
        "bytes_per_token": round(total_bytes / total_tokens, 4) if total_tokens else 0.0,
        "tokens_per_word_fertility": round(total_tokens / total_words, 4) if total_words else 0.0,
        "tokens_per_char": round(total_tokens / total_chars, 4) if total_chars else 0.0,
    }


def _tool_train_bpe(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_corpus(args.get("corpus"))
    num_merges = int(args.get("num_merges", 32))
    min_freq = int(args.get("min_freq", 2))
    summary, _ = _train_core(docs, num_merges, min_freq)
    return summary


def _tool_encode_text(args: dict[str, Any]) -> dict[str, Any]:
    merges, vocab = _parse_model(args.get("model"))
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("'text' must be a string.")
    token_ids = _encode_sequence(text, merges)
    metrics = _measure_texts([text], merges)
    result: dict[str, Any] = {
        "token_ids": token_ids,
        "token_count": len(token_ids),
        "raw_bytes": metrics["total_bytes"],
        "compression_ratio": metrics["compression_ratio"],
        "bytes_per_token": metrics["bytes_per_token"],
        "fertility": metrics["tokens_per_word_fertility"],
    }
    if bool(args.get("include_pieces", False)):
        result["pieces"] = [vocab[tid].decode("utf-8", errors="replace") for tid in token_ids]
    return result


def _tool_decode_tokens(args: dict[str, Any]) -> dict[str, Any]:
    _, vocab = _parse_model(args.get("model"))
    token_ids = args.get("token_ids")
    if not isinstance(token_ids, list):
        raise ValueError("'token_ids' must be an array of integers.")
    chunks: list[bytes] = []
    for idx, raw in enumerate(token_ids):
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError(f"Token id at index {idx} must be an integer.")
        piece = vocab.get(raw)
        if piece is None:
            raise ValueError(f"Unknown token id: {raw}")
        chunks.append(piece)
    data = b"".join(chunks)
    return {
        "text": data.decode("utf-8", errors="replace"),
        "byte_length": len(data),
        "token_count": len(token_ids),
    }


def _tool_compare_vocab_sizes(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_corpus(args.get("corpus"))
    eval_raw = args.get("eval_texts")
    eval_texts = _normalize_corpus(eval_raw) if eval_raw is not None else docs
    budgets_raw = args.get("merge_budgets")
    if not isinstance(budgets_raw, list) or not budgets_raw:
        raise ValueError("'merge_budgets' must be a non-empty array of integers.")
    min_freq = int(args.get("min_freq", 2))
    budgets = sorted({int(b) for b in budgets_raw})
    if any(b < 0 or b > 2048 for b in budgets):
        raise ValueError("All 'merge_budgets' entries must be within [0, 2048].")

    max_budget = max(budgets)
    full_summary, _ = _train_core(docs, max_budget, min_freq)
    full_merges = full_summary["model"]["merges"]

    rows: list[dict[str, Any]] = []
    for budget in budgets:
        sliced_merges = full_merges[:budget]
        metrics = _measure_texts(eval_texts, sliced_merges)
        rows.append(
            {
                "merge_budget": budget,
                "actual_merges": len(sliced_merges),
                "vocab_size": BASE_VOCAB_SIZE + len(sliced_merges),
                **metrics,
            }
        )

    best = max(rows, key=lambda r: (r["compression_ratio"], -r["vocab_size"]))
    return {
        "eval_doc_count": len(eval_texts),
        "max_merges_available": len(full_merges),
        "best_vocab_size": best["vocab_size"],
        "comparisons": rows,
    }


_DISPATCH = {
    "train_bpe": _tool_train_bpe,
    "encode_text": _tool_encode_text,
    "decode_tokens": _tool_decode_tokens,
    "compare_vocab_sizes": _tool_compare_vocab_sizes,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Token BPE Trainer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
