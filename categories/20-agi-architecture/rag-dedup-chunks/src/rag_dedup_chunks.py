"""Near-duplicate RAG chunk deduplicator using shingling, deterministic MinHash, and Jaccard similarity."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rag-dedup-chunks"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "find_duplicate_pairs",
        "description": "Identify exact and near-duplicate RAG chunk pairs meeting a Jaccard threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number", "default": 0.65},
                "shingle_size": {"type": "integer", "default": 2},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "deduplicate_chunks",
        "description": "Collapse near-duplicate chunk clusters while retaining canonical text and merged provenance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number", "default": 0.65},
                "shingle_size": {"type": "integer", "default": 2},
                "prefer": {"type": "string", "default": "longest"},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "estimate_minhash_similarity",
        "description": "Compare deterministic MinHash similarity estimate against exact shingle Jaccard for two texts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text_a": {"type": "string"},
                "text_b": {"type": "string"},
                "shingle_size": {"type": "integer", "default": 2},
                "num_hashes": {"type": "integer", "default": 64},
            },
            "required": ["text_a", "text_b"],
        },
    },
    {
        "name": "summarize_corpus_redundancy",
        "description": "Compute unique chunk ratio, cluster sizes, and estimated character/token index savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number", "default": 0.65},
                "shingle_size": {"type": "integer", "default": 2},
            },
            "required": ["chunks"],
        },
    },
]


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\u4e00-\u9fff]+", " ", text.lower())).strip()


def _shingles(text: str, k: int = 2) -> set[str]:
    norm = _normalize_text(text)
    if not norm:
        return set()
    latin = re.findall(r"[a-z0-9]+", norm)
    cjk = re.findall(r"[\u4e00-\u9fff]", norm)
    tokens = latin + cjk
    size = max(1, int(k))
    if len(tokens) < size:
        return {" ".join(tokens)}
    return {" ".join(tokens[i : i + size]) for i in range(len(tokens) - size + 1)}


def _minhash_signature(shingle_set: set[str], num_hashes: int = 64) -> list[int]:
    n = max(8, min(256, int(num_hashes)))
    if not shingle_set:
        return [0] * n
    sig = [2**64 - 1] * n
    for sh in shingle_set:
        raw = sh.encode("utf-8")
        for h_idx in range(n):
            digest = hashlib.blake2b(raw, digest_size=8, person=f"mh{h_idx:03d}".encode("ascii")).digest()
            val = int.from_bytes(digest, "big")
            if val < sig[h_idx]:
                sig[h_idx] = val
    return sig


def _jaccard(sa: set[str], sb: set[str]) -> float:
    if not sa and not sb:
        return 1.0
    union = sa | sb
    return (len(sa & sb) / len(union)) if union else 0.0


def _normalize_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(chunks):
        if isinstance(raw, str):
            out.append({"id": f"c-{idx + 1}", "text": raw, "source": f"src-{idx + 1}"})
        elif isinstance(raw, dict):
            cid = str(raw.get("id", f"c-{idx + 1}"))
            out.append({
                "id": cid,
                "text": str(raw.get("text", "")),
                "source": str(raw.get("source", cid)),
            })
        else:
            raise ValueError(f"chunk at index {idx} must be a dict or string")
    return out


def estimate_minhash_similarity(
    text_a: str,
    text_b: str,
    shingle_size: int = 2,
    num_hashes: int = 64,
) -> dict[str, Any]:
    """Compare MinHash estimated similarity and exact Jaccard over n-gram shingles."""
    if not isinstance(text_a, str) or not isinstance(text_b, str):
        raise ValueError("text_a and text_b must be strings")
    sa = _shingles(text_a, shingle_size)
    sb = _shingles(text_b, shingle_size)
    exact = _jaccard(sa, sb)
    sig_a = _minhash_signature(sa, num_hashes)
    sig_b = _minhash_signature(sb, num_hashes)
    est = sum(1 for x, y in zip(sig_a, sig_b) if x == y) / len(sig_a)
    return {
        "plugin_id": PLUGIN_ID,
        "shingle_size": max(1, int(shingle_size)),
        "num_hashes": len(sig_a),
        "exact_jaccard": round(exact, 4),
        "minhash_estimate": round(est, 4),
        "abs_error": round(abs(exact - est), 4),
    }


def find_duplicate_pairs(
    chunks: list[dict[str, Any]],
    threshold: float = 0.65,
    shingle_size: int = 2,
) -> dict[str, Any]:
    """Find exact and near-duplicate chunk pairs above the Jaccard threshold."""
    norm = _normalize_chunks(chunks)
    thresh = max(0.05, min(1.0, float(threshold)))
    shingle_sets = [_shingles(c["text"], shingle_size) for c in norm]
    exact_norm = [_normalize_text(c["text"]) for c in norm]

    pairs: list[dict[str, Any]] = []
    for i, j in itertools.combinations(range(len(norm)), 2):
        is_exact = bool(exact_norm[i]) and (exact_norm[i] == exact_norm[j])
        sim = 1.0 if is_exact else _jaccard(shingle_sets[i], shingle_sets[j])
        if sim >= thresh:
            pairs.append({
                "id_a": norm[i]["id"],
                "id_b": norm[j]["id"],
                "similarity": round(sim, 4),
                "kind": "exact" if is_exact else "near_duplicate",
            })

    pairs.sort(key=lambda p: (-p["similarity"], p["id_a"], p["id_b"]))
    return {
        "plugin_id": PLUGIN_ID,
        "chunk_count": len(norm),
        "threshold": thresh,
        "duplicate_pair_count": len(pairs),
        "pairs": pairs,
    }


def deduplicate_chunks(
    chunks: list[dict[str, Any]],
    threshold: float = 0.65,
    shingle_size: int = 2,
    prefer: str = "longest",
) -> dict[str, Any]:
    """Cluster duplicate chunks via union-find and keep one canonical chunk per cluster."""
    norm = _normalize_chunks(chunks)
    pair_res = find_duplicate_pairs(norm, threshold=threshold, shingle_size=shingle_size)
    idx_by_id = {c["id"]: i for i, c in enumerate(norm)}
    parent = list(range(len(norm)))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[rb] = ra

    for pair in pair_res["pairs"]:
        _union(idx_by_id[pair["id_a"]], idx_by_id[pair["id_b"]])

    groups: dict[int, list[dict[str, Any]]] = {}
    for i, ch in enumerate(norm):
        groups.setdefault(_find(i), []).append(ch)

    kept: list[dict[str, Any]] = []
    removed_ids: list[str] = []
    for root in sorted(groups):
        members = groups[root]
        if prefer == "first":
            canonical = members[0]
        else:
            canonical = max(members, key=lambda m: (len(m["text"]), -norm.index(m)))
        merged_sources = sorted({m["source"] for m in members})
        merged_ids = [m["id"] for m in members]
        for m in members:
            if m["id"] != canonical["id"]:
                removed_ids.append(m["id"])
        kept.append({
            "id": canonical["id"],
            "text": canonical["text"],
            "provenance_ids": merged_ids,
            "provenance_sources": merged_sources,
            "cluster_size": len(members),
        })

    return {
        "plugin_id": PLUGIN_ID,
        "original_count": len(norm),
        "unique_count": len(kept),
        "removed_count": len(removed_ids),
        "removed_ids": removed_ids,
        "dedup_ratio": round(len(removed_ids) / max(1, len(norm)), 4),
        "kept_chunks": kept,
    }


def summarize_corpus_redundancy(
    chunks: list[dict[str, Any]],
    threshold: float = 0.65,
    shingle_size: int = 2,
) -> dict[str, Any]:
    """Summarize exact/near-duplicate redundancy and character savings."""
    norm = _normalize_chunks(chunks)
    dedup = deduplicate_chunks(norm, threshold=threshold, shingle_size=shingle_size)
    chars_before = sum(len(c["text"]) for c in norm)
    chars_after = sum(len(c["text"]) for c in dedup["kept_chunks"])
    multi_clusters = [c["cluster_size"] for c in dedup["kept_chunks"] if c["cluster_size"] > 1]
    return {
        "plugin_id": PLUGIN_ID,
        "original_chunks": dedup["original_count"],
        "unique_chunks": dedup["unique_count"],
        "duplicate_clusters": len(multi_clusters),
        "largest_cluster": max(multi_clusters, default=1),
        "redundancy_ratio": dedup["dedup_ratio"],
        "chars_before": chars_before,
        "chars_after": chars_after,
        "chars_saved_pct": round((1.0 - chars_after / max(1, chars_before)) * 100.0, 2) if chars_before > 0 else 0.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "find_duplicate_pairs":
        return find_duplicate_pairs(
            chunks=args["chunks"],
            threshold=float(args.get("threshold", 0.65)),
            shingle_size=int(args.get("shingle_size", 2)),
        )
    if name == "deduplicate_chunks":
        return deduplicate_chunks(
            chunks=args["chunks"],
            threshold=float(args.get("threshold", 0.65)),
            shingle_size=int(args.get("shingle_size", 2)),
            prefer=str(args.get("prefer", "longest")),
        )
    if name == "estimate_minhash_similarity":
        return estimate_minhash_similarity(
            text_a=args["text_a"],
            text_b=args["text_b"],
            shingle_size=int(args.get("shingle_size", 2)),
            num_hashes=int(args.get("num_hashes", 64)),
        )
    if name == "summarize_corpus_redundancy":
        return summarize_corpus_redundancy(
            chunks=args["chunks"],
            threshold=float(args.get("threshold", 0.65)),
            shingle_size=int(args.get("shingle_size", 2)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Near-Duplicate Corpus Chunk Deduplicator CLI")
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
