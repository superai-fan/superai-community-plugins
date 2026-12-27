"""SimHash/Jaccard episodic memory deduplicator, conflict detector, and provenance-preserving merger."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-agent-memory-dedup"

STOPWORDS = frozenset({"the", "a", "an", "and", "or", "is", "are", "was", "to", "of", "in", "on", "for", "with"})
NEGATION_TOKENS = frozenset({"not", "never", "no", "dislike", "dislikes", "avoid", "avoids", "disable", "disabled", "off", "false"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_simhash",
        "description": "Compute deterministic 64-bit SimHash fingerprints for a list of memory strings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "texts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["texts"],
        },
    },
    {
        "name": "find_duplicates",
        "description": "Identify near-duplicate episodic memory pairs using SimHash Hamming similarity and Jaccard overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "jaccard_threshold": {"type": "number", "default": 0.55},
                "max_hamming_distance": {"type": "integer", "default": 12},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "merge_memories",
        "description": "Cluster near-duplicate memories, resolve conflicts by strategy, and preserve provenance IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "jaccard_threshold": {"type": "number", "default": 0.55},
                "resolution_strategy": {"type": "string", "enum": ["newest", "highest_confidence", "longest"], "default": "newest"},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "Detect fact_key mismatches and polarity contradictions across episodic memories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "resolution_strategy": {"type": "string", "enum": ["newest", "highest_confidence"], "default": "newest"},
            },
            "required": ["memories"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    ascii_t = [t for t in re.findall(r"[a-z0-9_]+", text.lower()) if t not in STOPWORDS and len(t) > 1]
    cjk_t: list[str] = []
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.append(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.append(run[i : i + 2])
    return ascii_t + cjk_t


def _simhash_int(tokens: list[str]) -> int:
    if not tokens:
        return 0
    weights = [0] * 64
    tf = Counter(tokens)
    for tok, cnt in tf.items():
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        val = int.from_bytes(digest[:8], "big")
        for bit in range(64):
            if (val >> bit) & 1:
                weights[bit] += cnt
            else:
                weights[bit] -= cnt
    result = 0
    for bit in range(64):
        if weights[bit] > 0:
            result |= 1 << bit
    return result


def _hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def _jaccard(set_a: set[str], set_b: set[str]) -> float:
    if not set_a and not set_b:
        return 1.0
    union = set_a | set_b
    return (len(set_a & set_b) / len(union)) if union else 0.0


def compute_simhash(texts: list[str]) -> dict[str, Any]:
    """Compute deterministic 64-bit SimHash fingerprints for input texts."""
    if not isinstance(texts, list) or not texts:
        raise ValueError("texts must be a non-empty list")
    out = []
    for idx, text in enumerate(texts):
        toks = _tokenize(str(text))
        fp = _simhash_int(toks)
        out.append({"index": idx, "simhash_hex": f"{fp:016x}", "token_count": len(toks)})
    return {"plugin_id": PLUGIN_ID, "count": len(out), "fingerprints": out}


def find_duplicates(
    memories: list[dict[str, Any]],
    jaccard_threshold: float = 0.55,
    max_hamming_distance: int = 12,
) -> dict[str, Any]:
    """Find near-duplicate memory pairs via SimHash Hamming distance and Jaccard overlap."""
    if not isinstance(memories, list):
        raise ValueError("memories must be a list")
    if not (0.0 < jaccard_threshold <= 1.0):
        raise ValueError("jaccard_threshold must be in (0, 1]")

    feats = []
    for mem in memories:
        toks = _tokenize(str(mem.get("text", "")))
        feats.append({"id": str(mem["id"]), "tokens": set(toks), "hash": _simhash_int(toks)})

    pairs = []
    for i in range(len(feats)):
        for j in range(i + 1, len(feats)):
            jac = _jaccard(feats[i]["tokens"], feats[j]["tokens"])
            ham = _hamming(feats[i]["hash"], feats[j]["hash"])
            if jac >= jaccard_threshold or ham <= max_hamming_distance:
                pairs.append(
                    {
                        "id_a": feats[i]["id"],
                        "id_b": feats[j]["id"],
                        "jaccard": round(jac, 4),
                        "hamming_distance": ham,
                        "matched_by": "both" if (jac >= jaccard_threshold and ham <= max_hamming_distance) else ("jaccard" if jac >= jaccard_threshold else "simhash"),
                    }
                )
    pairs.sort(key=lambda p: (-p["jaccard"], p["hamming_distance"]))
    return {"plugin_id": PLUGIN_ID, "memory_count": len(memories), "duplicate_pair_count": len(pairs), "pairs": pairs}


def _winner_key(mem: dict[str, Any], strategy: str) -> tuple[float, float, int]:
    ts = float(mem.get("timestamp", 0.0))
    conf = float(mem.get("confidence", 0.5))
    length = len(str(mem.get("text", "")))
    if strategy == "highest_confidence":
        return (conf, ts, length)
    if strategy == "longest":
        return (float(length), conf, ts)
    return (ts, conf, length)


def merge_memories(
    memories: list[dict[str, Any]],
    jaccard_threshold: float = 0.55,
    resolution_strategy: str = "newest",
) -> dict[str, Any]:
    """Cluster duplicate memories and synthesize provenance-preserving merged records."""
    if not isinstance(memories, list) or not memories:
        raise ValueError("memories must be a non-empty list")
    if resolution_strategy not in {"newest", "highest_confidence", "longest"}:
        raise ValueError("unsupported resolution_strategy")

    token_sets = [set(_tokenize(str(m.get("text", "")))) for m in memories]
    n = len(memories)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        for j in range(i + 1, n):
            if _jaccard(token_sets[i], token_sets[j]) >= jaccard_threshold:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri

    groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for i, mem in enumerate(memories):
        groups[find(i)].append(mem)

    merged_out = []
    merged_clusters = 0
    for idx, members in enumerate(sorted(groups.values(), key=lambda g: str(g[0]["id"])), start=1):
        canonical = max(members, key=lambda m: _winner_key(m, resolution_strategy))
        source_ids = sorted(str(m["id"]) for m in members)
        tags = sorted({str(t) for m in members for t in m.get("tags", [])})
        if len(members) > 1:
            merged_clusters += 1
        merged_out.append(
            {
                "id": f"mem_merged_{idx:03d}" if len(members) > 1 else str(canonical["id"]),
                "text": str(canonical.get("text", "")),
                "confidence": round(max(float(m.get("confidence", 0.5)) for m in members), 3),
                "timestamp": max(float(m.get("timestamp", 0.0)) for m in members),
                "tags": tags,
                "source_ids": source_ids,
                "superseded_ids": [sid for sid in source_ids if sid != str(canonical["id"])],
                "merge_count": len(members),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "input_count": n,
        "output_count": len(merged_out),
        "merged_cluster_count": merged_clusters,
        "dedup_reduction_ratio": round(1.0 - (len(merged_out) / n), 4),
        "resolution_strategy": resolution_strategy,
        "memories": merged_out,
    }


def _has_negation(text: str) -> bool:
    lower = text.lower()
    if any(re.search(rf"\b{re.escape(tok)}\b", lower) for tok in NEGATION_TOKENS):
        return True
    return any(zh in text for zh in ("不", "禁止", "禁用", "关闭", "避免"))


def _content_stem(text: str) -> set[str]:
    return {tok for tok in _tokenize(text) if tok not in NEGATION_TOKENS}


def detect_conflicts(memories: list[dict[str, Any]], resolution_strategy: str = "newest") -> dict[str, Any]:
    """Detect fact_key value conflicts and polarity contradictions across memories."""
    if not isinstance(memories, list):
        raise ValueError("memories must be a list")

    conflicts: list[dict[str, Any]] = []
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for mem in memories:
        fkey = mem.get("fact_key")
        if fkey:
            by_key[str(fkey)].append(mem)

    for fkey, items in sorted(by_key.items()):
        values = {json.dumps(m.get("value"), sort_keys=True, ensure_ascii=False) for m in items if "value" in m}
        if len(values) > 1:
            winner = max(items, key=lambda m: _winner_key(m, resolution_strategy))
            conflicts.append(
                {
                    "kind": "fact_key_mismatch",
                    "fact_key": fkey,
                    "memory_ids": sorted(str(m["id"]) for m in items),
                    "distinct_values": [json.loads(v) for v in sorted(values)],
                    "recommended_winner_id": str(winner["id"]),
                }
            )

    for i in range(len(memories)):
        for j in range(i + 1, len(memories)):
            ti, tj = str(memories[i].get("text", "")), str(memories[j].get("text", ""))
            ni, nj = _has_negation(ti), _has_negation(tj)
            if ni == nj:
                continue
            jac = _jaccard(_content_stem(ti), _content_stem(tj))
            if jac >= 0.5:
                winner = max([memories[i], memories[j]], key=lambda m: _winner_key(m, resolution_strategy))
                conflicts.append(
                    {
                        "kind": "polarity_contradiction",
                        "memory_ids": sorted([str(memories[i]["id"]), str(memories[j]["id"])]),
                        "topic_similarity": round(jac, 4),
                        "recommended_winner_id": str(winner["id"]),
                    }
                )

    return {"plugin_id": PLUGIN_ID, "conflict_count": len(conflicts), "conflicts": conflicts}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compute_simhash":
        return compute_simhash(texts=args["texts"])
    if name == "find_duplicates":
        return find_duplicates(
            memories=args["memories"],
            jaccard_threshold=float(args.get("jaccard_threshold", 0.55)),
            max_hamming_distance=int(args.get("max_hamming_distance", 12)),
        )
    if name == "merge_memories":
        return merge_memories(
            memories=args["memories"],
            jaccard_threshold=float(args.get("jaccard_threshold", 0.55)),
            resolution_strategy=str(args.get("resolution_strategy", "newest")),
        )
    if name == "detect_conflicts":
        return detect_conflicts(
            memories=args["memories"],
            resolution_strategy=str(args.get("resolution_strategy", "newest")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Episodic Memory Semantic Dedup & Merge Engine CLI")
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
