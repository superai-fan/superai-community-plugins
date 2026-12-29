"""RAG document chunking strategy comparator, quality analyzer, and TF-IDF recall tuner."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-rag-chunk-tuner"

STOPWORDS = frozenset(
    {
        "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "at",
        "by", "from", "is", "are", "was", "were", "be", "been", "this", "that", "it",
        "as", "not", "can", "will", "which", "what", "how", "when", "where",
    }
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "chunk_document",
        "description": "Split a document into chunks using fixed, sliding, sentence, or heading strategy with token and overlap metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "strategy": {"type": "string", "enum": ["fixed", "sliding", "sentence", "heading"], "default": "sentence"},
                "max_tokens": {"type": "integer", "default": 120},
                "overlap_tokens": {"type": "integer", "default": 20},
            },
            "required": ["text"],
        },
    },
    {
        "name": "analyze_chunks",
        "description": "Compute token variance, boundary integrity, duplicate ratio, and structural health for a list of chunks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "target_tokens": {"type": "integer", "default": 120},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "measure_recall",
        "description": "Benchmark TF-IDF cosine retrieval recall@k, MRR, and hit@1 over chunks for labeled test queries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "object"}, "description": "List of {query, expected_terms or expected_substring}."},
                "k_values": {"type": "array", "items": {"type": "integer"}, "default": [1, 3, 5]},
            },
            "required": ["chunks", "queries"],
        },
    },
    {
        "name": "compare_strategies",
        "description": "Compare multiple chunking strategies on the same document and labeled queries, ranking them by composite score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "queries": {"type": "array", "items": {"type": "object"}},
                "strategies": {"type": "array", "items": {"type": "object"}, "description": "Optional list of {name, strategy, max_tokens, overlap_tokens}."},
                "k_values": {"type": "array", "items": {"type": "integer"}, "default": [1, 3]},
            },
            "required": ["text", "queries"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    lowered = text.lower()
    ascii_toks = [t for t in re.findall(r"[a-z0-9_]+", lowered) if t not in STOPWORDS and len(t) > 1]
    cjk_runs = re.findall(r"[\u4e00-\u9fff]+", text)
    cjk_toks: list[str] = []
    for run in cjk_runs:
        if len(run) == 1:
            cjk_toks.append(run)
        else:
            for idx in range(len(run) - 1):
                cjk_toks.append(run[idx : idx + 2])
    return ascii_toks + cjk_toks


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(0, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _split_atomic_units(text: str) -> list[str]:
    return re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w\u4e00-\u9fff]+", text)


def _split_sentences(text: str) -> list[str]:
    raw_lines = text.splitlines()
    sentences: list[str] = []
    buffer: list[str] = []

    def flush_buffer() -> None:
        joined = " ".join(part.strip() for part in buffer if part.strip())
        if not joined:
            buffer.clear()
            return
        parts = re.split(r"(?<=[.!?;。！？；])\s+", joined)
        for p in parts:
            s = p.strip()
            if s:
                sentences.append(s)
        buffer.clear()

    for line in raw_lines:
        stripped = line.strip()
        if not stripped:
            flush_buffer()
        elif stripped.startswith("#"):
            flush_buffer()
            sentences.append(stripped)
        else:
            buffer.append(stripped)
    flush_buffer()
    return sentences


def _split_heading_sections(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_heading = ""
    current_lines: list[str] = []
    for line in text.splitlines():
        if re.match(r"^#{1,6}\s+", line.strip()):
            if current_lines or current_heading:
                body = "\n".join(current_lines).strip()
                if body or current_heading:
                    sections.append((current_heading, body))
            current_heading = line.strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_lines or current_heading:
        body = "\n".join(current_lines).strip()
        if body or current_heading:
            sections.append((current_heading, body))
    return sections


def _join_units(units: list[str]) -> str:
    if not units:
        return ""
    out: list[str] = [units[0]]
    for tok in units[1:]:
        prev = out[-1]
        is_cjk_pair = bool(re.search(r"[\u4e00-\u9fff]$", prev) and re.match(r"^[\u4e00-\u9fff]", tok))
        is_punct = bool(re.match(r"^[.,!?;:)\]]", tok))
        if is_cjk_pair or is_punct:
            out.append(tok)
        else:
            out.append(" " + tok)
    return "".join(out).strip()


def _make_chunk(idx: int, text: str, heading: str = "", strategy: str = "") -> dict[str, Any]:
    clean = text.strip()
    return {
        "id": f"chk_{idx:03d}",
        "index": idx,
        "text": clean,
        "heading": heading,
        "strategy": strategy,
        "tokens": max(1, _estimate_tokens(clean)) if clean else 0,
        "char_len": len(clean),
        "hash": hashlib.sha256(clean.encode("utf-8")).hexdigest()[:12],
    }


def _pack_segments(segments: list[str], max_tokens: int, overlap_tokens: int, heading: str, strategy: str, start_idx: int) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    current: list[str] = []
    current_toks = 0
    idx = start_idx

    for seg in segments:
        seg_toks = max(1, _estimate_tokens(seg))
        if current and current_toks + seg_toks > max_tokens:
            prefix = f"{heading}\n" if heading and not current[0].startswith("#") else ""
            chunks.append(_make_chunk(idx, prefix + "\n".join(current), heading, strategy))
            idx += 1
            if overlap_tokens > 0:
                kept: list[str] = []
                kept_toks = 0
                for prev in reversed(current):
                    pt = max(1, _estimate_tokens(prev))
                    if kept_toks + pt <= overlap_tokens:
                        kept.insert(0, prev)
                        kept_toks += pt
                    else:
                        break
                current = kept
                current_toks = kept_toks
            else:
                current = []
                current_toks = 0
        current.append(seg)
        current_toks += seg_toks

    if current:
        prefix = f"{heading}\n" if heading and not current[0].startswith("#") else ""
        chunks.append(_make_chunk(idx, prefix + "\n".join(current), heading, strategy))
    return chunks


def chunk_document(
    text: str,
    strategy: str = "sentence",
    max_tokens: int = 120,
    overlap_tokens: int = 20,
) -> dict[str, Any]:
    """Split a document according to the chosen RAG chunking strategy."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    if strategy not in {"fixed", "sliding", "sentence", "heading"}:
        raise ValueError(f"unsupported strategy: '{strategy}'")
    if max_tokens < 4:
        raise ValueError("max_tokens must be at least 4")
    if overlap_tokens < 0 or overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must satisfy 0 <= overlap_tokens < max_tokens")

    chunks: list[dict[str, Any]] = []
    if strategy in {"fixed", "sliding"}:
        units = _split_atomic_units(text)
        step = max_tokens if strategy == "fixed" else max(1, max_tokens - overlap_tokens)
        pos = 0
        idx = 1
        while pos < len(units):
            window = units[pos : pos + max_tokens]
            joined = _join_units(window)
            if joined:
                chunks.append(_make_chunk(idx, joined, "", strategy))
                idx += 1
            if pos + max_tokens >= len(units):
                break
            pos += step
    elif strategy == "sentence":
        sentences = _split_sentences(text)
        chunks = _pack_segments(sentences, max_tokens, overlap_tokens, "", "sentence", 1)
    else:
        sections = _split_heading_sections(text)
        next_idx = 1
        for heading, body in sections:
            body_sents = _split_sentences(body) if body else ([heading] if heading else [])
            if not body_sents:
                continue
            built = _pack_segments(body_sents, max_tokens, overlap_tokens, heading, "heading", next_idx)
            chunks.extend(built)
            next_idx += len(built)

    source_tokens = max(1, _estimate_tokens(text))
    total_chunk_tokens = sum(c["tokens"] for c in chunks)
    overlap_ratio = round(max(0.0, (total_chunk_tokens - source_tokens) / source_tokens), 4)
    return {
        "plugin_id": PLUGIN_ID,
        "strategy": strategy,
        "max_tokens": max_tokens,
        "overlap_tokens": overlap_tokens,
        "source_tokens": source_tokens,
        "total_chunk_tokens": total_chunk_tokens,
        "overlap_ratio": overlap_ratio,
        "chunk_count": len(chunks),
        "chunks": chunks,
    }


def _ends_cleanly(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    if stripped.startswith("#") and "\n" not in stripped:
        return True
    return stripped[-1] in ".!?;:。！？；：)]}\"'`"


def analyze_chunks(chunks: list[dict[str, Any]], target_tokens: int = 120) -> dict[str, Any]:
    """Audit chunk token distribution, boundary integrity, duplicates, and context."""
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list")
    toks = [int(c["tokens"]) if "tokens" in c else _estimate_tokens(str(c.get("text", ""))) for c in chunks]
    mean_t = statistics.mean(toks)
    stdev_t = statistics.pstdev(toks) if len(toks) > 1 else 0.0
    cv = round(stdev_t / mean_t, 4) if mean_t > 0 else 0.0

    clean_ends = sum(1 for c in chunks if _ends_cleanly(str(c.get("text", ""))))
    boundary_integrity = round(clean_ends / len(chunks), 4)

    with_heading = sum(1 for c in chunks if str(c.get("heading", "")).strip() or str(c.get("text", "")).lstrip().startswith("#"))
    heading_coverage = round(with_heading / len(chunks), 4)

    hashes = [hashlib.sha256(str(c.get("text", "")).strip().encode("utf-8")).hexdigest()[:12] for c in chunks]
    unique_count = len(set(hashes))
    duplicate_ratio = round(1.0 - (unique_count / len(chunks)), 4)

    oversized = sum(1 for t in toks if t > target_tokens * 1.15)
    undersized = sum(1 for t in toks if t < max(5, target_tokens * 0.25))

    return {
        "plugin_id": PLUGIN_ID,
        "chunk_count": len(chunks),
        "token_stats": {
            "min": min(toks),
            "max": max(toks),
            "mean": round(mean_t, 2),
            "stdev": round(stdev_t, 2),
            "variance": round(stdev_t * stdev_t, 2),
            "cv": cv,
            "oversized_count": oversized,
            "undersized_count": undersized,
        },
        "boundary_integrity": boundary_integrity,
        "heading_coverage": heading_coverage,
        "duplicate_ratio": duplicate_ratio,
    }


def _build_tfidf(docs_tokens: list[list[str]]) -> tuple[list[dict[str, float]], dict[str, float]]:
    n_docs = len(docs_tokens)
    df: Counter[str] = Counter()
    for toks in docs_tokens:
        for term in set(toks):
            df[term] += 1
    idf = {term: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0 for term, freq in df.items()}
    vectors = []
    for toks in docs_tokens:
        tf = Counter(toks)
        total = max(1, len(toks))
        vectors.append({term: (cnt / total) * idf[term] for term, cnt in tf.items()})
    return vectors, idf


def _cosine(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    dot = sum(val * vec_b[k] for k, val in vec_a.items() if k in vec_b)
    na = math.sqrt(sum(v * v for v in vec_a.values()))
    nb = math.sqrt(sum(v * v for v in vec_b.values()))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0


def _chunk_is_relevant(chunk_text: str, query_spec: dict[str, Any]) -> bool:
    lower = chunk_text.lower()
    sub = query_spec.get("expected_substring")
    if isinstance(sub, str) and sub.strip() and sub.lower() in lower:
        return True
    terms = query_spec.get("expected_terms")
    if isinstance(terms, list) and terms:
        hits = sum(1 for t in terms if str(t).lower() in lower)
        return hits >= max(1, math.ceil(len(terms) * 0.6))
    return False


def measure_recall(
    chunks: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    k_values: list[int] | None = None,
) -> dict[str, Any]:
    """Evaluate TF-IDF cosine retrieval recall@k and MRR across test queries."""
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    ks = sorted({int(k) for k in (k_values or [1, 3, 5]) if int(k) >= 1})
    if not ks:
        raise ValueError("k_values must contain positive integers")

    docs_tokens = [_tokenize(str(c.get("text", ""))) for c in chunks]
    vectors, idf = _build_tfidf(docs_tokens)
    recall_hits: dict[int, list[float]] = {k: [] for k in ks}
    rr_list: list[float] = []
    details: list[dict[str, Any]] = []

    for qspec in queries:
        qtext = str(qspec["query"])
        qtoks = _tokenize(qtext)
        qtf = Counter(qtoks)
        qlen = max(1, len(qtoks))
        qvec = {t: (cnt / qlen) * idf.get(t, 1.0) for t, cnt in qtf.items()}

        scored = [(_cosine(qvec, vec), idx) for idx, vec in enumerate(vectors)]
        scored.sort(key=lambda item: (-item[0], item[1]))
        ranked_ids = [idx for _, idx in scored]
        rel_flags = [_chunk_is_relevant(str(chunks[i].get("text", "")), qspec) for i in ranked_ids]

        first_rank = next((r + 1 for r, is_rel in enumerate(rel_flags) if is_rel), None)
        rr = (1.0 / first_rank) if first_rank is not None else 0.0
        rr_list.append(rr)
        per_k: dict[str, float] = {}
        for k in ks:
            hit = 1.0 if any(rel_flags[:k]) else 0.0
            recall_hits[k].append(hit)
            per_k[f"recall@{k}"] = hit

        top_preview = [
            {"id": chunks[i].get("id", f"idx_{i}"), "score": round(score, 4), "relevant": _chunk_is_relevant(str(chunks[i].get("text", "")), qspec)}
            for score, i in scored[: max(ks)]
        ]
        details.append({"query": qtext, "reciprocal_rank": round(rr, 4), "hits": per_k, "top_chunks": top_preview})

    metrics = {f"recall@{k}": round(statistics.mean(vals), 4) for k, vals in recall_hits.items()}
    return {
        "plugin_id": PLUGIN_ID,
        "query_count": len(queries),
        "mrr": round(statistics.mean(rr_list), 4),
        "metrics": metrics,
        "query_details": details,
    }


def compare_strategies(
    text: str,
    queries: list[dict[str, Any]],
    strategies: list[dict[str, Any]] | None = None,
    k_values: list[int] | None = None,
) -> dict[str, Any]:
    """Run multiple chunking strategies and rank them by retrieval and structure score."""
    default_grid = [
        {"name": "fixed_80", "strategy": "fixed", "max_tokens": 80, "overlap_tokens": 0},
        {"name": "sliding_80_20", "strategy": "sliding", "max_tokens": 80, "overlap_tokens": 20},
        {"name": "sentence_100_20", "strategy": "sentence", "max_tokens": 100, "overlap_tokens": 20},
        {"name": "heading_120_20", "strategy": "heading", "max_tokens": 120, "overlap_tokens": 20},
    ]
    grid = strategies if strategies else default_grid
    ks = k_values or [1, 3]
    rows: list[dict[str, Any]] = []

    for cfg in grid:
        name = str(cfg.get("name", cfg["strategy"]))
        chunked = chunk_document(
            text=text,
            strategy=str(cfg["strategy"]),
            max_tokens=int(cfg.get("max_tokens", 100)),
            overlap_tokens=int(cfg.get("overlap_tokens", 0)),
        )
        health = analyze_chunks(chunked["chunks"], target_tokens=int(cfg.get("max_tokens", 100)))
        bench = measure_recall(chunked["chunks"], queries, k_values=ks)
        top_k_key = f"recall@{max(ks)}"
        composite = (
            0.45 * bench["mrr"]
            + 0.30 * bench["metrics"].get(top_k_key, 0.0)
            + 0.15 * health["boundary_integrity"]
            + 0.10 * max(0.0, 1.0 - min(1.0, chunked["overlap_ratio"]))
        )
        rows.append(
            {
                "name": name,
                "strategy": cfg["strategy"],
                "max_tokens": chunked["max_tokens"],
                "overlap_tokens": chunked["overlap_tokens"],
                "chunk_count": chunked["chunk_count"],
                "overlap_ratio": chunked["overlap_ratio"],
                "boundary_integrity": health["boundary_integrity"],
                "token_cv": health["token_stats"]["cv"],
                "mrr": bench["mrr"],
                "retrieval_metrics": bench["metrics"],
                "composite_score": round(composite, 4),
            }
        )

    rows.sort(key=lambda r: (-r["composite_score"], -r["mrr"], r["name"]))
    return {
        "plugin_id": PLUGIN_ID,
        "recommended": rows[0]["name"] if rows else None,
        "comparison": rows,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "chunk_document":
        return chunk_document(
            text=args["text"],
            strategy=str(args.get("strategy", "sentence")),
            max_tokens=int(args.get("max_tokens", 120)),
            overlap_tokens=int(args.get("overlap_tokens", 20)),
        )
    if name == "analyze_chunks":
        return analyze_chunks(
            chunks=args["chunks"],
            target_tokens=int(args.get("target_tokens", 120)),
        )
    if name == "measure_recall":
        return measure_recall(
            chunks=args["chunks"],
            queries=args["queries"],
            k_values=args.get("k_values"),
        )
    if name == "compare_strategies":
        return compare_strategies(
            text=args["text"],
            queries=args["queries"],
            strategies=args.get("strategies"),
            k_values=args.get("k_values"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="RAG Chunking & Retrieval Quality Tuner CLI")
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
