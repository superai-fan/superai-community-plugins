"""Pure-stdlib BM25 + char n-gram + tag-boosted hybrid memory retriever with RRF."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-bm25-hybrid-recall"

_EN_STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "that", "the", "to", "was", "were", "will",
    "with", "this", "these", "those", "or", "but", "not", "can", "into", "about",
})

_SEGMENT_RE = re.compile(
    r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+|[A-Za-z0-9]+(?:[-_'][A-Za-z0-9]+)*"
)
_CJK_RE = re.compile(r"^[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_index",
        "description": "Tokenize documents and return inverted index statistics, avg length, and top IDF terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "remove_stopwords": {"type": "boolean"},
                "ngram_size": {"type": "integer"},
                "top_idf_limit": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "hybrid_search",
        "description": "Search memory documents using BM25 + char n-gram + tag-boosted RRF with filters and decay.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "string"},
                "top_k": {"type": "integer"},
                "query_tags": {"type": "array", "items": {"type": "string"}},
                "filters": {"type": "object"},
                "k1": {"type": "number"},
                "b": {"type": "number"},
                "rrf_k": {"type": "integer"},
                "weights": {"type": "object"},
                "half_life_days": {"type": "number"},
                "reference_time": {"type": "string"},
                "remove_stopwords": {"type": "boolean"},
                "ngram_size": {"type": "integer"},
            },
            "required": ["documents", "query"],
        },
    },
    {
        "name": "explain_match",
        "description": "Explain per-document BM25 term breakdown, char n-gram overlap, tag boost, and RRF rank score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "string"},
                "doc_id": {"type": "string"},
                "query_tags": {"type": "array", "items": {"type": "string"}},
                "k1": {"type": "number"},
                "b": {"type": "number"},
                "rrf_k": {"type": "integer"},
                "weights": {"type": "object"},
                "half_life_days": {"type": "number"},
                "reference_time": {"type": "string"},
            },
            "required": ["documents", "query", "doc_id"],
        },
    },
    {
        "name": "tokenize_text",
        "description": "Inspect EN+CJK bigram tokens, char n-grams, and term frequencies for text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "remove_stopwords": {"type": "boolean"},
                "ngram_size": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "evaluate_recall",
        "description": "Evaluate Recall@K, Precision@K, Hit@K, MRR, and NDCG@K over labeled queries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "object"}},
                "k": {"type": "integer"},
                "weights": {"type": "object"},
                "rrf_k": {"type": "integer"},
                "half_life_days": {"type": "number"},
                "reference_time": {"type": "string"},
            },
            "required": ["documents", "queries"],
        },
    },
]


def _parse_timestamp(value: Any) -> datetime | None:
    """Parse an ISO-8601 string or epoch seconds into a timezone-aware UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    raise ValueError(f"Unsupported timestamp value: {value!r}")


def _normalize_doc(doc: dict[str, Any], idx: int) -> dict[str, Any]:
    """Validate and normalize a raw memory document dictionary."""
    if not isinstance(doc, dict):
        raise ValueError(f"Document at index {idx} must be an object")
    doc_id = str(doc.get("id", f"doc-{idx}")).strip()
    if not doc_id:
        raise ValueError(f"Document at index {idx} has empty id")
    title = str(doc.get("title", "") or "")
    body = str(doc.get("text", doc.get("content", "")) or "")
    tags_raw = doc.get("tags", [])
    if isinstance(tags_raw, str):
        tags = [t.strip().lower() for t in tags_raw.split(",") if t.strip()]
    elif isinstance(tags_raw, list):
        tags = sorted({str(t).strip().lower() for t in tags_raw if str(t).strip()})
    else:
        raise ValueError(f"Document {doc_id} tags must be a list or comma-separated string")
    source = str(doc.get("source", "") or "").strip().lower()
    ts = _parse_timestamp(doc.get("timestamp"))
    combined = f"{title} {body} {' '.join(tags)}".strip()
    return {
        "id": doc_id,
        "title": title,
        "text": body,
        "tags": tags,
        "source": source,
        "timestamp": ts,
        "timestamp_raw": doc.get("timestamp"),
        "combined": combined,
        "metadata": doc.get("metadata", {}) if isinstance(doc.get("metadata", {}), dict) else {},
    }


def tokenize_en_cjk(text: str, remove_stopwords: bool = True) -> list[str]:
    """Tokenize mixed English and CJK text using lowercase words and CJK bigrams."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    tokens: list[str] = []
    for seg in _SEGMENT_RE.findall(text):
        if _CJK_RE.match(seg):
            if len(seg) == 1:
                tokens.append(seg)
            else:
                for i in range(len(seg) - 1):
                    tokens.append(seg[i : i + 2])
        else:
            word = seg.lower()
            if remove_stopwords and word in _EN_STOPWORDS:
                continue
            tokens.append(word)
    return tokens


def extract_char_ngrams(text: str, ngram_size: int = 3) -> Counter[str]:
    """Extract normalized character n-grams for fuzzy and partial-match retrieval."""
    if ngram_size < 2 or ngram_size > 6:
        raise ValueError("ngram_size must be between 2 and 6")
    compact = re.sub(r"\s+", " ", text.lower()).strip()
    if not compact:
        return Counter()
    if len(compact) < ngram_size:
        return Counter([compact])
    counts: Counter[str] = Counter()
    for i in range(len(compact) - ngram_size + 1):
        gram = compact[i : i + ngram_size]
        if gram.strip():
            counts[gram] += 1
    return counts


def _cosine_counter(a: Counter[str], b: Counter[str]) -> float:
    """Compute cosine similarity between two sparse frequency counters."""
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(val * b.get(key, 0) for key, val in a.items())
    if dot == 0:
        return 0.0
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _create_index(
    documents: list[dict[str, Any]],
    remove_stopwords: bool = True,
    ngram_size: int = 3,
) -> dict[str, Any]:
    """Build an in-memory inverted index with lengths, IDF, and char n-gram vectors."""
    if not isinstance(documents, list):
        raise ValueError("documents must be a list")
    norm_docs: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    postings: dict[str, list[tuple[str, int]]] = defaultdict(list)
    doc_tf: dict[str, Counter[str]] = {}
    doc_len: dict[str, int] = {}
    doc_ngrams: dict[str, Counter[str]] = {}
    tag_df: Counter[str] = Counter()

    for idx, raw in enumerate(documents):
        doc = _normalize_doc(raw, idx)
        doc_id = doc["id"]
        if doc_id in seen_ids:
            raise ValueError(f"Duplicate document id: {doc_id}")
        seen_ids.add(doc_id)
        norm_docs.append(doc)
        toks = tokenize_en_cjk(doc["combined"], remove_stopwords=remove_stopwords)
        tf = Counter(toks)
        doc_tf[doc_id] = tf
        doc_len[doc_id] = len(toks)
        for term, freq in tf.items():
            postings[term].append((doc_id, freq))
        doc_ngrams[doc_id] = extract_char_ngrams(doc["combined"], ngram_size=ngram_size)
        for tag in doc["tags"]:
            tag_df[tag] += 1

    total_docs = len(norm_docs)
    avgdl = (sum(doc_len.values()) / total_docs) if total_docs else 0.0
    idf: dict[str, float] = {}
    for term, plist in postings.items():
        df = len(plist)
        idf[term] = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))

    return {
        "docs": norm_docs,
        "docs_by_id": {d["id"]: d for d in norm_docs},
        "total_docs": total_docs,
        "avgdl": avgdl,
        "postings": dict(postings),
        "idf": idf,
        "doc_tf": doc_tf,
        "doc_len": doc_len,
        "doc_ngrams": doc_ngrams,
        "tag_df": dict(tag_df),
        "remove_stopwords": remove_stopwords,
        "ngram_size": ngram_size,
    }


def _passes_filters(doc: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    """Return True if a normalized document satisfies all provided metadata filters."""
    if not filters:
        return True
    if not isinstance(filters, dict):
        raise ValueError("filters must be an object")
    req_tags = filters.get("tags")
    if req_tags:
        wanted = {str(t).strip().lower() for t in req_tags if str(t).strip()}
        doc_tags = set(doc["tags"])
        match_mode = str(filters.get("tag_match", "any")).lower()
        if match_mode == "all":
            if not wanted.issubset(doc_tags):
                return False
        elif not wanted.intersection(doc_tags):
            return False
    req_source = filters.get("source")
    if req_source:
        allowed = (
            {str(s).strip().lower() for s in req_source}
            if isinstance(req_source, list)
            else {str(req_source).strip().lower()}
        )
        if doc["source"] not in allowed:
            return False
    min_ts = _parse_timestamp(filters.get("min_timestamp"))
    if min_ts is not None:
        if doc["timestamp"] is None or doc["timestamp"] < min_ts:
            return False
    max_ts = _parse_timestamp(filters.get("max_timestamp"))
    if max_ts is not None:
        if doc["timestamp"] is None or doc["timestamp"] > max_ts:
            return False
    return True


def _bm25_score_doc(
    index: dict[str, Any],
    doc_id: str,
    query_tokens: list[str],
    k1: float,
    b: float,
) -> tuple[float, list[dict[str, Any]]]:
    """Compute BM25 score and per-term breakdown for one document."""
    tf_map = index["doc_tf"][doc_id]
    dl = index["doc_len"][doc_id]
    avgdl = index["avgdl"] or 1.0
    idf_map = index["idf"]
    total = 0.0
    breakdown: list[dict[str, Any]] = []
    seen_terms = Counter(query_tokens)
    for term, qtf in seen_terms.items():
        tf = tf_map.get(term, 0)
        if tf == 0:
            continue
        idf = idf_map.get(term, 0.0)
        denom = tf + k1 * (1.0 - b + b * (dl / avgdl))
        term_score = idf * ((tf * (k1 + 1.0)) / denom) * qtf
        total += term_score
        breakdown.append({
            "term": term,
            "doc_tf": tf,
            "query_tf": qtf,
            "idf": round(idf, 5),
            "score": round(term_score, 5),
        })
    breakdown.sort(key=lambda item: item["score"], reverse=True)
    return total, breakdown


def _recency_multiplier(
    doc_ts: datetime | None,
    ref_ts: datetime | None,
    half_life_days: float | None,
) -> float:
    """Compute exponential recency decay multiplier in (0, 1]."""
    if not half_life_days or half_life_days <= 0 or doc_ts is None or ref_ts is None:
        return 1.0
    age_days = max(0.0, (ref_ts - doc_ts).total_seconds() / 86400.0)
    return math.exp(-math.log(2.0) * age_days / half_life_days)


def _rank_map(scores: dict[str, float]) -> dict[str, int]:
    """Convert positive scores to 1-based dense ranks (deterministic tie-break by id)."""
    ordered = sorted(
        ((doc_id, sc) for doc_id, sc in scores.items() if sc > 0.0),
        key=lambda item: (-item[1], item[0]),
    )
    return {doc_id: rank for rank, (doc_id, _) in enumerate(ordered, start=1)}


def _score_corpus(
    index: dict[str, Any],
    query: str,
    query_tags: list[str] | None = None,
    filters: dict[str, Any] | None = None,
    k1: float = 1.5,
    b: float = 0.75,
    rrf_k: int = 60,
    weights: dict[str, float] | None = None,
    half_life_days: float | None = None,
    reference_time: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run hybrid scoring across indexed documents and return full ranked rows."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if k1 < 0 or not (0.0 <= b <= 1.0):
        raise ValueError("k1 must be >= 0 and b must be within [0, 1]")
    if rrf_k <= 0:
        raise ValueError("rrf_k must be a positive integer")

    w_cfg = {"bm25": 1.0, "ngram": 0.75, "tag": 0.5}
    if weights:
        if not isinstance(weights, dict):
            raise ValueError("weights must be an object")
        for key in ("bm25", "ngram", "tag"):
            if key in weights:
                w_cfg[key] = max(0.0, float(weights[key]))

    q_tokens = tokenize_en_cjk(query, remove_stopwords=index["remove_stopwords"])
    q_ngrams = extract_char_ngrams(query, ngram_size=index["ngram_size"])
    explicit_tags = bool(query_tags)
    q_tags = {str(t).strip().lower() for t in (query_tags or []) if str(t).strip()}
    if not q_tags:
        q_tags = set(q_tokens)
    tag_weight = w_cfg["tag"] if explicit_tags else (w_cfg["tag"] * 0.2)
    ref_ts = _parse_timestamp(reference_time)
    if ref_ts is None and half_life_days:
        dated = [d["timestamp"] for d in index["docs"] if d["timestamp"] is not None]
        ref_ts = max(dated) if dated else None

    eligible = [d for d in index["docs"] if _passes_filters(d, filters)]
    bm25_scores: dict[str, float] = {}
    bm25_details: dict[str, list[dict[str, Any]]] = {}
    ngram_scores: dict[str, float] = {}
    tag_scores: dict[str, float] = {}
    matched_tags_map: dict[str, list[str]] = {}
    decay_map: dict[str, float] = {}
    phrase_bonus: dict[str, float] = {}
    norm_query = query.strip().lower()

    for doc in eligible:
        doc_id = doc["id"]
        bm25_val, detail = _bm25_score_doc(index, doc_id, q_tokens, k1=k1, b=b)
        bm25_scores[doc_id] = bm25_val
        bm25_details[doc_id] = detail
        ngram_scores[doc_id] = _cosine_counter(q_ngrams, index["doc_ngrams"][doc_id])
        overlap = sorted(q_tags.intersection(doc["tags"]))
        matched_tags_map[doc_id] = overlap
        tag_scores[doc_id] = (len(overlap) / len(q_tags)) if (overlap and q_tags) else 0.0
        phrase_bonus[doc_id] = 0.25 if (len(norm_query) >= 3 and norm_query in doc["combined"].lower()) else 0.0
        decay_map[doc_id] = _recency_multiplier(doc["timestamp"], ref_ts, half_life_days)

    bm25_ranks = _rank_map(bm25_scores)
    ngram_ranks = _rank_map(ngram_scores)
    tag_ranks = _rank_map(tag_scores)

    rows: list[dict[str, Any]] = []
    for doc in eligible:
        doc_id = doc["id"]
        c_bm25 = (w_cfg["bm25"] / (rrf_k + bm25_ranks[doc_id])) if doc_id in bm25_ranks else 0.0
        c_ngram = (w_cfg["ngram"] / (rrf_k + ngram_ranks[doc_id])) if doc_id in ngram_ranks else 0.0
        c_tag = (tag_weight / (rrf_k + tag_ranks[doc_id])) if doc_id in tag_ranks else 0.0
        rrf_raw = c_bm25 + c_ngram + c_tag
        if rrf_raw == 0.0:
            continue
        p_mult = 1.0 + phrase_bonus[doc_id]
        decay = decay_map[doc_id]
        final_score = rrf_raw * p_mult * decay
        rows.append({
            "id": doc_id,
            "title": doc["title"],
            "source": doc["source"],
            "tags": doc["tags"],
            "timestamp": doc["timestamp_raw"],
            "score": round(final_score, 6),
            "rrf_score": round(rrf_raw, 6),
            "bm25_score": round(bm25_scores[doc_id], 5),
            "ngram_score": round(ngram_scores[doc_id], 5),
            "tag_score": round(tag_scores[doc_id], 5),
            "phrase_multiplier": round(p_mult, 4),
            "recency_multiplier": round(decay, 5),
            "ranks": {
                "bm25": bm25_ranks.get(doc_id),
                "ngram": ngram_ranks.get(doc_id),
                "tag": tag_ranks.get(doc_id),
            },
            "rrf_contributions": {
                "bm25": round(c_bm25, 6),
                "ngram": round(c_ngram, 6),
                "tag": round(c_tag, 6),
            },
            "matched_tags": matched_tags_map[doc_id],
            "bm25_terms": bm25_details[doc_id],
            "snippet": doc["text"][:160],
        })

    rows.sort(key=lambda r: (-r["score"], r["id"]))
    meta = {
        "query_tokens": q_tokens,
        "eligible_docs": len(eligible),
        "total_docs": index["total_docs"],
        "weights": w_cfg,
        "rrf_k": rrf_k,
        "half_life_days": half_life_days,
        "reference_time": ref_ts.isoformat() if ref_ts else None,
    }
    return rows, meta


def tokenize_text(text: str, remove_stopwords: bool = True, ngram_size: int = 3) -> dict[str, Any]:
    """Inspect EN+CJK word/bigram tokens, char n-grams, and term frequencies."""
    tokens = tokenize_en_cjk(text, remove_stopwords=remove_stopwords)
    ngrams = extract_char_ngrams(text, ngram_size=ngram_size)
    return {
        "text_length": len(text),
        "token_count": len(tokens),
        "tokens": tokens,
        "term_frequencies": dict(Counter(tokens).most_common(30)),
        "ngram_size": ngram_size,
        "ngram_count": sum(ngrams.values()),
        "top_ngrams": dict(ngrams.most_common(20)),
    }


def build_index(
    documents: list[dict[str, Any]],
    remove_stopwords: bool = True,
    ngram_size: int = 3,
    top_idf_limit: int = 15,
) -> dict[str, Any]:
    """Build an inverted index summary for a memory corpus."""
    idx = _create_index(documents, remove_stopwords=remove_stopwords, ngram_size=ngram_size)
    top_idf = sorted(idx["idf"].items(), key=lambda item: (-item[1], item[0]))[: max(1, int(top_idf_limit))]
    lengths = idx["doc_len"]
    return {
        "total_docs": idx["total_docs"],
        "vocab_size": len(idx["postings"]),
        "avg_doc_length": round(idx["avgdl"], 4),
        "doc_lengths": lengths,
        "total_ngrams": sum(sum(c.values()) for c in idx["doc_ngrams"].values()),
        "unique_tags": len(idx["tag_df"]),
        "tag_counts": dict(sorted(idx["tag_df"].items())),
        "top_idf_terms": [{"term": t, "df": len(idx["postings"][t]), "idf": round(v, 5)} for t, v in top_idf],
    }


def hybrid_search(
    documents: list[dict[str, Any]],
    query: str,
    top_k: int = 10,
    query_tags: list[str] | None = None,
    filters: dict[str, Any] | None = None,
    k1: float = 1.5,
    b: float = 0.75,
    rrf_k: int = 60,
    weights: dict[str, float] | None = None,
    half_life_days: float | None = None,
    reference_time: str | None = None,
    remove_stopwords: bool = True,
    ngram_size: int = 3,
) -> dict[str, Any]:
    """Query a memory corpus with hybrid BM25 + char n-gram + tag RRF ranking."""
    if top_k <= 0:
        raise ValueError("top_k must be a positive integer")
    idx = _create_index(documents, remove_stopwords=remove_stopwords, ngram_size=ngram_size)
    rows, meta = _score_corpus(
        idx,
        query=query,
        query_tags=query_tags,
        filters=filters,
        k1=k1,
        b=b,
        rrf_k=rrf_k,
        weights=weights,
        half_life_days=half_life_days,
        reference_time=reference_time,
    )
    trimmed = rows[:top_k]
    for rank, item in enumerate(trimmed, start=1):
        item["rank"] = rank
    return {
        "query": query,
        "meta": meta,
        "returned": len(trimmed),
        "total_matches": len(rows),
        "results": trimmed,
    }


def explain_match(
    documents: list[dict[str, Any]],
    query: str,
    doc_id: str,
    query_tags: list[str] | None = None,
    k1: float = 1.5,
    b: float = 0.75,
    rrf_k: int = 60,
    weights: dict[str, float] | None = None,
    half_life_days: float | None = None,
    reference_time: str | None = None,
) -> dict[str, Any]:
    """Return a detailed scoring explanation for one document against a query."""
    idx = _create_index(documents)
    if doc_id not in idx["docs_by_id"]:
        raise ValueError(f"Document not found: {doc_id}")
    rows, meta = _score_corpus(
        idx,
        query=query,
        query_tags=query_tags,
        k1=k1,
        b=b,
        rrf_k=rrf_k,
        weights=weights,
        half_life_days=half_life_days,
        reference_time=reference_time,
    )
    q_ngrams = extract_char_ngrams(query, ngram_size=idx["ngram_size"])
    d_ngrams = idx["doc_ngrams"][doc_id]
    shared_ngrams = sorted(set(q_ngrams).intersection(d_ngrams))
    rank_pos = next((i for i, r in enumerate(rows, start=1) if r["id"] == doc_id), None)
    match_row = next((r for r in rows if r["id"] == doc_id), None)
    if match_row is None:
        return {
            "doc_id": doc_id,
            "query": query,
            "matched": False,
            "rank": None,
            "score": 0.0,
            "doc_length": idx["doc_len"][doc_id],
            "avg_doc_length": round(idx["avgdl"], 4),
            "shared_ngrams": [],
            "meta": meta,
        }
    return {
        "doc_id": doc_id,
        "query": query,
        "matched": True,
        "rank": rank_pos,
        "doc_length": idx["doc_len"][doc_id],
        "avg_doc_length": round(idx["avgdl"], 4),
        "shared_ngrams": shared_ngrams[:30],
        "shared_ngram_count": len(shared_ngrams),
        "breakdown": match_row,
        "meta": meta,
    }


def evaluate_recall(
    documents: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    k: int = 5,
    weights: dict[str, float] | None = None,
    rrf_k: int = 60,
    half_life_days: float | None = None,
    reference_time: str | None = None,
) -> dict[str, Any]:
    """Evaluate Recall@K, Precision@K, Hit@K, MRR, and NDCG@K across labeled queries."""
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    if k <= 0:
        raise ValueError("k must be a positive integer")
    idx = _create_index(documents)
    recalls: list[float] = []
    precisions: list[float] = []
    hits: list[float] = []
    rrs: list[float] = []
    ndcgs: list[float] = []
    per_query: list[dict[str, Any]] = []

    for i, item in enumerate(queries):
        if not isinstance(item, dict) or "query" not in item:
            raise ValueError(f"Query entry {i} must be an object containing 'query'")
        rel_set = {str(x) for x in item.get("relevant_ids", []) if str(x)}
        if not rel_set:
            raise ValueError(f"Query entry {i} must include non-empty 'relevant_ids'")
        rows, _ = _score_corpus(
            idx,
            query=str(item["query"]),
            query_tags=item.get("query_tags"),
            filters=item.get("filters"),
            rrf_k=rrf_k,
            weights=weights,
            half_life_days=half_life_days,
            reference_time=reference_time,
        )
        top_ids = [r["id"] for r in rows[:k]]
        found = [doc_id for doc_id in top_ids if doc_id in rel_set]
        rec = len(found) / len(rel_set)
        prec = len(found) / k
        hit = 1.0 if found else 0.0
        rr = 0.0
        for rank, doc_id in enumerate(rows, start=1):
            if doc_id["id"] in rel_set:
                rr = 1.0 / rank
                break
        dcg = sum(1.0 / math.log2(rank + 1) for rank, doc_id in enumerate(top_ids, start=1) if doc_id in rel_set)
        ideal_hits = min(len(rel_set), k)
        idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
        ndcg = (dcg / idcg) if idcg > 0 else 0.0
        recalls.append(rec)
        precisions.append(prec)
        hits.append(hit)
        rrs.append(rr)
        ndcgs.append(ndcg)
        per_query.append({
            "query": str(item["query"]),
            "relevant_ids": sorted(rel_set),
            "top_k_ids": top_ids,
            "recall_at_k": round(rec, 5),
            "precision_at_k": round(prec, 5),
            "hit_at_k": hit,
            "reciprocal_rank": round(rr, 5),
            "ndcg_at_k": round(ndcg, 5),
        })

    n = len(per_query)
    return {
        "k": k,
        "num_queries": n,
        "recall_at_k": round(sum(recalls) / n, 5),
        "precision_at_k": round(sum(precisions) / n, 5),
        "hit_rate_at_k": round(sum(hits) / n, 5),
        "mrr": round(sum(rrs) / n, 5),
        "ndcg_at_k": round(sum(ndcgs) / n, 5),
        "per_query": per_query,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_index":
            result = build_index(
                args["documents"],
                remove_stopwords=bool(args.get("remove_stopwords", True)),
                ngram_size=int(args.get("ngram_size", 3)),
                top_idf_limit=int(args.get("top_idf_limit", 15)),
            )
        elif tool_name == "hybrid_search":
            result = hybrid_search(
                args["documents"],
                args["query"],
                top_k=int(args.get("top_k", 10)),
                query_tags=args.get("query_tags"),
                filters=args.get("filters"),
                k1=float(args.get("k1", 1.5)),
                b=float(args.get("b", 0.75)),
                rrf_k=int(args.get("rrf_k", 60)),
                weights=args.get("weights"),
                half_life_days=float(args["half_life_days"]) if args.get("half_life_days") is not None else None,
                reference_time=args.get("reference_time"),
                remove_stopwords=bool(args.get("remove_stopwords", True)),
                ngram_size=int(args.get("ngram_size", 3)),
            )
        elif tool_name == "explain_match":
            result = explain_match(
                args["documents"],
                args["query"],
                args["doc_id"],
                query_tags=args.get("query_tags"),
                k1=float(args.get("k1", 1.5)),
                b=float(args.get("b", 0.75)),
                rrf_k=int(args.get("rrf_k", 60)),
                weights=args.get("weights"),
                half_life_days=float(args["half_life_days"]) if args.get("half_life_days") is not None else None,
                reference_time=args.get("reference_time"),
            )
        elif tool_name == "tokenize_text":
            result = tokenize_text(
                args["text"],
                remove_stopwords=bool(args.get("remove_stopwords", True)),
                ngram_size=int(args.get("ngram_size", 3)),
            )
        elif tool_name == "evaluate_recall":
            result = evaluate_recall(
                args["documents"],
                args["queries"],
                k=int(args.get("k", 5)),
                weights=args.get("weights"),
                rrf_k=int(args.get("rrf_k", 60)),
                half_life_days=float(args["half_life_days"]) if args.get("half_life_days") is not None else None,
                reference_time=args.get("reference_time"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="BM25 hybrid memory retriever")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
