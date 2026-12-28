"""Cognitive memory decay, SM-2 scheduling, hybrid retrieval, consolidation, and budget pruning."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import copy
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-memory-decay-sim"

STOPWORDS = frozenset(
    {
        "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "at",
        "by", "from", "is", "are", "was", "were", "be", "been", "this", "that", "it",
    }
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_decay",
        "description": "Compute Ebbinghaus forgetting retention curves and apply SM-2 spaced repetition review events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}, "description": "Memory records with id, text, age_days, stability_days, importance, sm2 state."},
                "horizon_days": {"type": "number", "default": 0.0, "description": "Additional elapsed days to advance."},
                "curve": {"type": "string", "enum": ["exponential", "power_law"], "default": "exponential"},
                "reviews": {"type": "array", "items": {"type": "object"}, "description": "Optional [{id, quality}] SM-2 review updates (quality 0..5)."},
                "recall_threshold": {"type": "number", "default": 0.35},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "retrieve_memories",
        "description": "Rank memories using hybrid BM25 + TF-IDF cosine similarity fused with retention, importance, and recency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "memories": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer", "default": 5},
                "weights": {"type": "object", "description": "Optional weights for bm25, tfidf, retention, importance, recency."},
                "bm25_k1": {"type": "number", "default": 1.5},
                "bm25_b": {"type": "number", "default": 0.75},
            },
            "required": ["query", "memories"],
        },
    },
    {
        "name": "consolidate_memories",
        "description": "Cluster related episodic memories via TF-IDF cosine similarity and synthesize canonical semantic records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number", "default": 0.35},
                "min_cluster_size": {"type": "integer", "default": 2},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "prune_to_budget",
        "description": "Prune memories to fit inside a token budget while preserving pinned items and category quotas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "token_budget": {"type": "integer"},
                "strategy": {"type": "string", "enum": ["value_per_token", "highest_retention", "recency_first"], "default": "value_per_token"},
                "min_per_category": {"type": "object", "description": "Optional {category: count} minimum retention quotas."},
            },
            "required": ["memories", "token_budget"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    lowered = text.lower()
    ascii_tokens = [tok for tok in re.findall(r"[a-z0-9_]+", lowered) if tok not in STOPWORDS and len(tok) > 1]
    cjk_runs = re.findall(r"[\u4e00-\u9fff]+", text)
    cjk_tokens: list[str] = []
    for run in cjk_runs:
        if len(run) == 1:
            cjk_tokens.append(run)
        else:
            for idx in range(len(run) - 1):
                cjk_tokens.append(run[idx : idx + 2])
    return ascii_tokens + cjk_tokens


def _estimate_tokens(text: str) -> int:
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    ascii_words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    estimated = int(math.ceil(cjk_chars * 1.1 + ascii_words * 1.3 + punct * 0.5))
    return max(1, estimated)


def _retention_score(
    age_days: float,
    stability_days: float,
    curve: str = "exponential",
    access_count: int = 0,
    importance: float = 0.5,
) -> float:
    safe_age = max(0.0, float(age_days))
    importance_boost = 0.6 + 0.8 * max(0.0, min(1.0, float(importance)))
    rehearsal_boost = 1.0 + 0.25 * math.log1p(max(0, int(access_count)))
    effective_stability = max(0.1, float(stability_days) * importance_boost * rehearsal_boost)
    if curve == "power_law":
        return 1.0 / ((1.0 + safe_age / effective_stability) ** 0.8)
    return math.exp(-safe_age / effective_stability)


def _sm2_update(
    quality: int,
    repetitions: int = 0,
    interval_days: float = 1.0,
    easiness_factor: float = 2.5,
) -> dict[str, Any]:
    q = max(0, min(5, int(quality)))
    ef = float(easiness_factor)
    reps = int(repetitions)
    interval = float(interval_days)

    if q < 3:
        reps = 0
        interval = 1.0
    else:
        if reps == 0:
            interval = 1.0
        elif reps == 1:
            interval = 6.0
        else:
            interval = round(interval * ef, 2)
        reps += 1

    ef = ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    ef = round(max(1.3, ef), 4)
    return {
        "quality": q,
        "repetitions": reps,
        "interval_days": round(interval, 2),
        "easiness_factor": ef,
    }


def _classify_band(retention: float, threshold: float) -> str:
    if retention >= 0.75:
        return "fresh"
    if retention >= max(0.5, threshold + 0.15):
        return "consolidate_soon"
    if retention >= threshold:
        return "at_risk"
    return "forgotten"


def simulate_decay(
    memories: list[dict[str, Any]],
    horizon_days: float = 0.0,
    curve: str = "exponential",
    reviews: list[dict[str, Any]] | None = None,
    recall_threshold: float = 0.35,
) -> dict[str, Any]:
    """Advance cognitive memory decay and apply optional SM-2 review events."""
    if not isinstance(memories, list):
        raise ValueError("memories must be a list")
    if curve not in {"exponential", "power_law"}:
        raise ValueError("curve must be 'exponential' or 'power_law'")
    if horizon_days < 0:
        raise ValueError("horizon_days must be non-negative")

    review_map: dict[str, int] = {}
    for ev in reviews or []:
        if "id" in ev and "quality" in ev:
            review_map[str(ev["id"])] = int(ev["quality"])

    updated: list[dict[str, Any]] = []
    band_counts: Counter[str] = Counter()
    due_for_review: list[str] = []

    for mem in memories:
        mid = str(mem["id"])
        age = max(0.0, float(mem.get("age_days", 0.0)) + float(horizon_days))
        stability = max(0.1, float(mem.get("stability_days", 7.0)))
        importance = max(0.0, min(1.0, float(mem.get("importance", 0.5))))
        access_count = int(mem.get("access_count", 0))
        sm2_in = mem.get("sm2", {}) if isinstance(mem.get("sm2"), dict) else {}
        reps = int(sm2_in.get("repetitions", 0))
        interval = float(sm2_in.get("interval_days", stability))
        ef = float(sm2_in.get("easiness_factor", 2.5))

        sm2_result = None
        if mid in review_map:
            sm2_result = _sm2_update(review_map[mid], reps, interval, ef)
            reps = sm2_result["repetitions"]
            interval = sm2_result["interval_days"]
            ef = sm2_result["easiness_factor"]
            if review_map[mid] >= 3:
                age = 0.0
                access_count += 1
                stability = max(stability, interval)
            else:
                stability = max(0.5, stability * 0.5)

        retention = round(_retention_score(age, stability, curve, access_count, importance), 4)
        band = _classify_band(retention, recall_threshold)
        band_counts[band] += 1
        needs_review = band in {"at_risk", "forgotten"} or age >= interval
        if needs_review:
            due_for_review.append(mid)

        record = copy.deepcopy(mem)
        record.update(
            {
                "age_days": round(age, 2),
                "stability_days": round(stability, 2),
                "access_count": access_count,
                "retention": retention,
                "band": band,
                "needs_review": needs_review,
                "sm2": {
                    "repetitions": reps,
                    "interval_days": round(interval, 2),
                    "easiness_factor": round(ef, 4),
                    "next_review_in_days": round(max(0.0, interval - age), 2),
                },
            }
        )
        if sm2_result is not None:
            record["last_review_quality"] = sm2_result["quality"]
        updated.append(record)

    avg_retention = round(sum(m["retention"] for m in updated) / len(updated), 4) if updated else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "curve": curve,
        "horizon_days": horizon_days,
        "memory_count": len(updated),
        "average_retention": avg_retention,
        "band_counts": dict(band_counts),
        "due_for_review": due_for_review,
        "memories": updated,
    }


def _build_tfidf_vectors(docs_tokens: list[list[str]]) -> tuple[list[dict[str, float]], dict[str, float]]:
    n_docs = len(docs_tokens)
    df: Counter[str] = Counter()
    for tokens in docs_tokens:
        for term in set(tokens):
            df[term] += 1
    idf = {term: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0 for term, freq in df.items()}
    vectors: list[dict[str, float]] = []
    for tokens in docs_tokens:
        tf = Counter(tokens)
        total = max(1, len(tokens))
        vec = {term: (count / total) * idf[term] for term, count in tf.items()}
        vectors.append(vec)
    return vectors, idf


def _cosine_sim(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    dot = sum(val * vec_b[term] for term, val in vec_a.items() if term in vec_b)
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def retrieve_memories(
    query: str,
    memories: list[dict[str, Any]],
    top_k: int = 5,
    weights: dict[str, float] | None = None,
    bm25_k1: float = 1.5,
    bm25_b: float = 0.75,
) -> dict[str, Any]:
    """Retrieve and rank memories via hybrid BM25 + TF-IDF + retention + importance + recency."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not isinstance(memories, list):
        raise ValueError("memories must be a list")
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    if not memories:
        return {"plugin_id": PLUGIN_ID, "query": query, "hits": []}

    w = {
        "bm25": 0.35,
        "tfidf": 0.25,
        "retention": 0.20,
        "importance": 0.12,
        "recency": 0.08,
    }
    if isinstance(weights, dict):
        for k, v in weights.items():
            if k in w:
                w[k] = max(0.0, float(v))
    w_sum = sum(w.values()) or 1.0
    w = {k: v / w_sum for k, v in w.items()}

    docs_tokens = [_tokenize(str(m.get("text", "")) + " " + " ".join(m.get("tags", []))) for m in memories]
    query_tokens = _tokenize(query)
    vectors, idf = _build_tfidf_vectors(docs_tokens)
    q_tf = Counter(query_tokens)
    q_len = max(1, len(query_tokens))
    q_vec = {term: (cnt / q_len) * idf.get(term, 1.0) for term, cnt in q_tf.items()}

    n_docs = len(docs_tokens)
    df: Counter[str] = Counter()
    for tokens in docs_tokens:
        for t in set(tokens):
            df[t] += 1
    avgdl = sum(len(t) for t in docs_tokens) / max(1, n_docs)

    raw_bm25: list[float] = []
    for tokens in docs_tokens:
        tf = Counter(tokens)
        dl = len(tokens)
        score = 0.0
        for term in query_tokens:
            f = tf.get(term, 0)
            if f == 0:
                continue
            bm25_idf = math.log((n_docs - df[term] + 0.5) / (df[term] + 0.5) + 1.0)
            denom = f + bm25_k1 * (1.0 - bm25_b + bm25_b * (dl / max(1.0, avgdl)))
            score += bm25_idf * ((f * (bm25_k1 + 1.0)) / denom)
        raw_bm25.append(score)
    max_bm25 = max(raw_bm25) if raw_bm25 else 0.0

    scored: list[dict[str, Any]] = []
    for idx, mem in enumerate(memories):
        bm25_norm = (raw_bm25[idx] / max_bm25) if max_bm25 > 0 else 0.0
        tfidf_sim = _cosine_sim(q_vec, vectors[idx])
        age = max(0.0, float(mem.get("age_days", 0.0)))
        stability = max(0.1, float(mem.get("stability_days", 7.0)))
        importance = max(0.0, min(1.0, float(mem.get("importance", 0.5))))
        retention = (
            float(mem["retention"])
            if "retention" in mem
            else _retention_score(age, stability, "exponential", int(mem.get("access_count", 0)), importance)
        )
        recency = 1.0 / (1.0 + age / 7.0)
        final = (
            w["bm25"] * bm25_norm
            + w["tfidf"] * tfidf_sim
            + w["retention"] * retention
            + w["importance"] * importance
            + w["recency"] * recency
        )
        scored.append(
            {
                "id": str(mem["id"]),
                "text": mem.get("text", ""),
                "category": mem.get("category", "general"),
                "final_score": round(final, 4),
                "breakdown": {
                    "bm25": round(bm25_norm, 4),
                    "tfidf": round(tfidf_sim, 4),
                    "retention": round(retention, 4),
                    "importance": round(importance, 4),
                    "recency": round(recency, 4),
                },
            }
        )

    scored.sort(key=lambda item: (-item["final_score"], item["id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "query": query,
        "weights": {k: round(v, 4) for k, v in w.items()},
        "hits": scored[:top_k],
    }


def consolidate_memories(
    memories: list[dict[str, Any]],
    similarity_threshold: float = 0.35,
    min_cluster_size: int = 2,
) -> dict[str, Any]:
    """Cluster similar episodic memories and synthesize canonical semantic memories."""
    if not isinstance(memories, list):
        raise ValueError("memories must be a list")
    if not (0.0 < similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be in (0, 1]")
    if min_cluster_size < 2:
        raise ValueError("min_cluster_size must be at least 2")

    episodic = [m for m in memories if m.get("memory_type", "episodic") == "episodic"]
    if not episodic:
        return {
            "plugin_id": PLUGIN_ID,
            "semantic_created": [],
            "archived_episode_ids": [],
            "retained_episode_ids": [],
        }

    docs_tokens = [_tokenize(str(m.get("text", "")) + " " + " ".join(m.get("tags", []))) for m in episodic]
    vectors, _ = _build_tfidf_vectors(docs_tokens)
    n = len(episodic)

    # Union-Find clustering using pairwise TF-IDF cosine similarity.
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(n):
        for j in range(i + 1, n):
            if _cosine_sim(vectors[i], vectors[j]) >= similarity_threshold:
                union(i, j)

    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        clusters[find(i)].append(i)

    semantic_created: list[dict[str, Any]] = []
    archived_ids: list[str] = []
    retained_ids: list[str] = []
    cluster_idx = 1

    for members in sorted(clusters.values(), key=lambda idxs: idxs[0]):
        if len(members) < min_cluster_size:
            retained_ids.extend(str(episodic[i]["id"]) for i in members)
            continue

        member_records = [episodic[i] for i in members]
        source_ids = [str(m["id"]) for m in member_records]
        archived_ids.extend(source_ids)

        tag_counts: Counter[str] = Counter()
        term_weights: Counter[str] = Counter()
        for idx, rec in zip(members, member_records):
            for tag in rec.get("tags", []):
                tag_counts[str(tag)] += 1
            for term, weight in vectors[idx].items():
                term_weights[term] += weight

        top_terms = [t for t, _ in term_weights.most_common(6)]
        merged_tags = [t for t, _ in tag_counts.most_common(8)]
        avg_importance = sum(float(m.get("importance", 0.5)) for m in member_records) / len(member_records)
        max_stability = max(float(m.get("stability_days", 7.0)) for m in member_records)
        boosted_stability = round(max_stability * (1.0 + 0.5 * math.log1p(len(member_records))), 2)
        representative = max(
            member_records,
            key=lambda m: (float(m.get("importance", 0.5)), len(str(m.get("text", "")))),
        )
        category_counts = Counter(str(m.get("category", "general")) for m in member_records)

        semantic_created.append(
            {
                "id": f"sem_{cluster_idx:03d}",
                "memory_type": "semantic",
                "category": category_counts.most_common(1)[0][0],
                "summary": str(representative.get("text", "")).strip(),
                "keywords": top_terms,
                "tags": merged_tags,
                "source_episode_ids": source_ids,
                "support_count": len(member_records),
                "confidence": round(min(0.99, 0.55 + 0.1 * len(member_records)), 3),
                "importance": round(min(1.0, avg_importance + 0.1), 3),
                "stability_days": boosted_stability,
                "age_days": 0.0,
            }
        )
        cluster_idx += 1

    return {
        "plugin_id": PLUGIN_ID,
        "input_episodic_count": n,
        "cluster_count": len(semantic_created),
        "semantic_created": semantic_created,
        "archived_episode_ids": archived_ids,
        "retained_episode_ids": retained_ids,
    }


def prune_to_budget(
    memories: list[dict[str, Any]],
    token_budget: int,
    strategy: str = "value_per_token",
    min_per_category: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Prune memories to fit a token budget while honoring pinned flags and quotas."""
    if not isinstance(memories, list):
        raise ValueError("memories must be a list")
    if not isinstance(token_budget, int) or isinstance(token_budget, bool) or token_budget < 0:
        raise ValueError("token_budget must be a non-negative integer")
    if strategy not in {"value_per_token", "highest_retention", "recency_first"}:
        raise ValueError(f"unsupported strategy: '{strategy}'")

    enriched: list[dict[str, Any]] = []
    for mem in memories:
        text = str(mem.get("text", mem.get("summary", "")))
        tokens = int(mem["tokens"]) if "tokens" in mem else _estimate_tokens(text)
        tokens = max(1, tokens)
        age = max(0.0, float(mem.get("age_days", 0.0)))
        stability = max(0.1, float(mem.get("stability_days", 7.0)))
        importance = max(0.0, min(1.0, float(mem.get("importance", 0.5))))
        retention = (
            float(mem["retention"])
            if "retention" in mem
            else _retention_score(age, stability, "exponential", int(mem.get("access_count", 0)), importance)
        )
        utility = max(0.01, retention * (0.4 + 0.6 * importance))
        enriched.append(
            {
                "id": str(mem["id"]),
                "category": str(mem.get("category", "general")),
                "pinned": bool(mem.get("pinned", False)),
                "tokens": tokens,
                "age_days": age,
                "retention": round(retention, 4),
                "importance": round(importance, 4),
                "utility": round(utility, 4),
                "value_per_token": round(utility / tokens, 6),
            }
        )

    def sort_key(item: dict[str, Any]) -> tuple[float, str]:
        if strategy == "highest_retention":
            return (-item["retention"], item["id"])
        if strategy == "recency_first":
            return (item["age_days"], item["id"])
        return (-item["value_per_token"], item["id"])

    kept_ids: set[str] = set()
    used_tokens = 0
    cat_kept: Counter[str] = Counter()

    # Pass 1: pinned items always prioritized.
    for item in sorted((x for x in enriched if x["pinned"]), key=sort_key):
        if used_tokens + item["tokens"] <= token_budget:
            kept_ids.add(item["id"])
            used_tokens += item["tokens"]
            cat_kept[item["category"]] += 1

    # Pass 2: category quotas.
    if isinstance(min_per_category, dict):
        for cat, quota in sorted(min_per_category.items()):
            needed = int(quota) - cat_kept[cat]
            if needed <= 0:
                continue
            candidates = sorted(
                (x for x in enriched if x["category"] == cat and x["id"] not in kept_ids),
                key=sort_key,
            )
            for item in candidates:
                if needed <= 0:
                    break
                if used_tokens + item["tokens"] <= token_budget:
                    kept_ids.add(item["id"])
                    used_tokens += item["tokens"]
                    cat_kept[cat] += 1
                    needed -= 1

    # Pass 3: fill remaining budget greedily by strategy.
    for item in sorted((x for x in enriched if x["id"] not in kept_ids), key=sort_key):
        if used_tokens + item["tokens"] <= token_budget:
            kept_ids.add(item["id"])
            used_tokens += item["tokens"]
            cat_kept[item["category"]] += 1

    kept = [x for x in enriched if x["id"] in kept_ids]
    dropped = [x for x in enriched if x["id"] not in kept_ids]
    total_utility = sum(x["utility"] for x in enriched)
    kept_utility = sum(x["utility"] for x in kept)

    return {
        "plugin_id": PLUGIN_ID,
        "strategy": strategy,
        "token_budget": token_budget,
        "tokens_used": used_tokens,
        "budget_utilization": round(used_tokens / token_budget, 4) if token_budget > 0 else 0.0,
        "kept_count": len(kept),
        "dropped_count": len(dropped),
        "utility_retained_ratio": round(kept_utility / total_utility, 4) if total_utility > 0 else 1.0,
        "kept": kept,
        "dropped": dropped,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_decay":
        return simulate_decay(
            memories=args["memories"],
            horizon_days=float(args.get("horizon_days", 0.0)),
            curve=str(args.get("curve", "exponential")),
            reviews=args.get("reviews"),
            recall_threshold=float(args.get("recall_threshold", 0.35)),
        )
    if name == "retrieve_memories":
        return retrieve_memories(
            query=args["query"],
            memories=args["memories"],
            top_k=int(args.get("top_k", 5)),
            weights=args.get("weights"),
            bm25_k1=float(args.get("bm25_k1", 1.5)),
            bm25_b=float(args.get("bm25_b", 0.75)),
        )
    if name == "consolidate_memories":
        return consolidate_memories(
            memories=args["memories"],
            similarity_threshold=float(args.get("similarity_threshold", 0.35)),
            min_cluster_size=int(args.get("min_cluster_size", 2)),
        )
    if name == "prune_to_budget":
        return prune_to_budget(
            memories=args["memories"],
            token_budget=int(args["token_budget"]),
            strategy=str(args.get("strategy", "value_per_token")),
            min_per_category=args.get("min_per_category"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Cognitive Memory Consolidation & Decay Engine CLI")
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
