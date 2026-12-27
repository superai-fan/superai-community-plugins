"""Pure-stdlib SimHash and MinHash/LSH near-duplicate memory detector."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-dedupe-simhash-lab"

_SEG_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")
_MOD_MASK = (1 << 64) - 1
_MERSENNE = (1 << 61) - 1

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_simhash",
        "description": "Compute 64-bit SimHash fingerprints and token shingle counts for input texts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "texts": {"type": "array"},
                "shingle_size": {"type": "integer"},
            },
            "required": ["texts"],
        },
    },
    {
        "name": "compare_pair",
        "description": "Compare two texts via SimHash Hamming distance, MinHash estimate, and exact Jaccard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left": {"type": "string"},
                "right": {"type": "string"},
                "num_perm": {"type": "integer"},
                "shingle_size": {"type": "integer"},
            },
            "required": ["left", "right"],
        },
    },
    {
        "name": "minhash_lsh_pairs",
        "description": "Find near-duplicate candidate pairs using MinHash signatures and LSH banding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "num_perm": {"type": "integer"},
                "bands": {"type": "integer"},
                "min_jaccard": {"type": "number"},
                "shingle_size": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "dedupe_memories",
        "description": "Cluster near-duplicate memories via SimHash or MinHash and retain canonical entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "method": {"type": "string", "enum": ["simhash", "minhash"]},
                "max_hamming": {"type": "integer"},
                "min_jaccard": {"type": "number"},
                "num_perm": {"type": "integer"},
                "keep_strategy": {"type": "string", "enum": ["longest", "newest", "highest_score"]},
                "shingle_size": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "benchmark_dedupe",
        "description": "Compare SimHash and MinHash detection precision/recall against exact Jaccard threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "exact_threshold": {"type": "number"},
                "max_hamming": {"type": "integer"},
                "num_perm": {"type": "integer"},
                "shingle_size": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
]


def _tokenize_en_cjk(text: str) -> list[str]:
    """Tokenize mixed English words and CJK character bigrams."""
    tokens: list[str] = []
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                tokens.append(seg)
            else:
                for i in range(len(seg) - 1):
                    tokens.append(seg[i : i + 2])
        else:
            tokens.append(seg.lower())
    return tokens


def _extract_shingles(text: str, shingle_size: int = 2) -> list[str]:
    """Build word/bigram shingles from tokenized EN+CJK text."""
    if shingle_size < 1 or shingle_size > 5:
        raise ValueError("shingle_size must be between 1 and 5")
    toks = _tokenize_en_cjk(text)
    if not toks:
        return []
    if len(toks) < shingle_size:
        return toks
    if shingle_size == 1:
        return toks
    return [" ".join(toks[i : i + shingle_size]) for i in range(len(toks) - shingle_size + 1)]


def _hash64(value: str) -> int:
    """Stable 64-bit hash via BLAKE2b."""
    digest = hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, byteorder="big", signed=False)


def _simhash_int(features: list[str]) -> int:
    """Compute 64-bit weighted SimHash integer fingerprint."""
    if not features:
        return 0
    weights = [0] * 64
    counts = Counter(features)
    for feat, w in counts.items():
        hv = _hash64(feat)
        for bit in range(64):
            if (hv >> bit) & 1:
                weights[bit] += w
            else:
                weights[bit] -= w
    fp = 0
    for bit, val in enumerate(weights):
        if val > 0:
            fp |= (1 << bit)
    return fp & _MOD_MASK


def _hamming(a: int, b: int) -> int:
    """Count differing bit positions between two 64-bit fingerprints."""
    return (a ^ b).bit_count()


def _perm_params(num_perm: int) -> list[tuple[int, int]]:
    """Generate deterministic linear hash permutation parameters."""
    params: list[tuple[int, int]] = []
    for i in range(num_perm):
        seed_a = hashlib.sha256(f"mh-a-{i}".encode("utf-8")).digest()
        seed_b = hashlib.sha256(f"mh-b-{i}".encode("utf-8")).digest()
        a = (int.from_bytes(seed_a[:8], "big") % (_MERSENNE - 1)) | 1
        b = int.from_bytes(seed_b[:8], "big") % _MERSENNE
        params.append((a, b))
    return params


def _minhash_sig(feature_set: set[str], params: list[tuple[int, int]]) -> list[int]:
    """Compute deterministic MinHash signature vector for a feature set."""
    if not feature_set:
        return [_MERSENNE] * len(params)
    hashed = [_hash64(f) % _MERSENNE for f in feature_set]
    sig: list[int] = []
    for a, b in params:
        sig.append(min((a * x + b) % _MERSENNE for x in hashed))
    return sig


def _est_jaccard(sig_a: list[int], sig_b: list[int]) -> float:
    """Estimate Jaccard similarity from two equal-length MinHash signatures."""
    if not sig_a:
        return 0.0
    matches = sum(1 for x, y in zip(sig_a, sig_b) if x == y)
    return matches / len(sig_a)


def _exact_jaccard(set_a: set[str], set_b: set[str]) -> float:
    """Compute exact Jaccard similarity between two sets."""
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a.intersection(set_b))
    return inter / len(set_a.union(set_b))


def _normalize_docs(documents: list[dict[str, Any]], shingle_size: int) -> list[dict[str, Any]]:
    """Validate document list and precompute tokens, shingles, and SimHash."""
    if not isinstance(documents, list):
        raise ValueError("documents must be a list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(documents):
        if not isinstance(raw, dict):
            raise ValueError(f"Document at index {idx} must be an object")
        did = str(raw.get("id", f"doc-{idx + 1}")).strip()
        if not did or did in seen:
            raise ValueError(f"Invalid or duplicate document id: {did!r}")
        seen.add(did)
        text = str(raw.get("text", raw.get("content", "")) or "")
        shingles = _extract_shingles(text, shingle_size=shingle_size)
        out.append({
            "id": did,
            "text": text,
            "timestamp": str(raw.get("timestamp", "") or ""),
            "score": float(raw.get("score", 0.0)),
            "shingles": shingles,
            "shingle_set": set(shingles),
            "simhash": _simhash_int(shingles),
        })
    return out


def compute_simhash(texts: list[Any], shingle_size: int = 2) -> dict[str, Any]:
    """Compute 64-bit SimHash hex fingerprints for strings or {id, text} objects."""
    if not isinstance(texts, list):
        raise ValueError("texts must be a list")
    rows = []
    for idx, item in enumerate(texts):
        if isinstance(item, dict):
            did = str(item.get("id", f"t-{idx + 1}"))
            body = str(item.get("text", ""))
        else:
            did = f"t-{idx + 1}"
            body = str(item)
        feats = _extract_shingles(body, shingle_size=shingle_size)
        fp = _simhash_int(feats)
        rows.append({
            "id": did,
            "simhash_hex": f"{fp:016x}",
            "token_count": len(_tokenize_en_cjk(body)),
            "shingle_count": len(feats),
        })
    return {"count": len(rows), "shingle_size": shingle_size, "fingerprints": rows}


def compare_pair(
    left: str,
    right: str,
    num_perm: int = 64,
    shingle_size: int = 2,
) -> dict[str, Any]:
    """Compare two texts across SimHash, MinHash, and exact Jaccard metrics."""
    if num_perm < 8 or num_perm > 256:
        raise ValueError("num_perm must be between 8 and 256")
    fa = _extract_shingles(left, shingle_size=shingle_size)
    fb = _extract_shingles(right, shingle_size=shingle_size)
    sa = _simhash_int(fa)
    sb = _simhash_int(fb)
    ham = _hamming(sa, sb)
    params = _perm_params(num_perm)
    mha = _minhash_sig(set(fa), params)
    mhb = _minhash_sig(set(fb), params)
    return {
        "left_simhash": f"{sa:016x}",
        "right_simhash": f"{sb:016x}",
        "hamming_distance": ham,
        "simhash_similarity": round(1.0 - (ham / 64.0), 4),
        "minhash_jaccard": round(_est_jaccard(mha, mhb), 4),
        "exact_jaccard": round(_exact_jaccard(set(fa), set(fb)), 4),
    }


def minhash_lsh_pairs(
    documents: list[dict[str, Any]],
    num_perm: int = 64,
    bands: int = 16,
    min_jaccard: float = 0.5,
    shingle_size: int = 2,
) -> dict[str, Any]:
    """Discover candidate near-duplicate pairs using MinHash signatures and LSH banding."""
    if num_perm < 8 or bands < 1 or num_perm % bands != 0:
        raise ValueError("num_perm must be >= 8 and evenly divisible by bands")
    docs = _normalize_docs(documents, shingle_size=shingle_size)
    params = _perm_params(num_perm)
    sigs = [_minhash_sig(d["shingle_set"], params) for d in docs]
    rows_per_band = num_perm // bands
    buckets: dict[tuple[int, tuple[int, ...]], list[int]] = defaultdict(list)
    for idx, sig in enumerate(sigs):
        for b in range(bands):
            start = b * rows_per_band
            buckets[(b, tuple(sig[start : start + rows_per_band]))].append(idx)

    cand_pairs: set[tuple[int, int]] = set()
    for members in buckets.values():
        if len(members) > 1:
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    a, b = min(members[i], members[j]), max(members[i], members[j])
                    cand_pairs.add((a, b))

    hits = []
    for a, b in sorted(cand_pairs):
        est = _est_jaccard(sigs[a], sigs[b])
        if est >= min_jaccard:
            hits.append({
                "pair": [docs[a]["id"], docs[b]["id"]],
                "estimated_jaccard": round(est, 4),
                "exact_jaccard": round(_exact_jaccard(docs[a]["shingle_set"], docs[b]["shingle_set"]), 4),
            })
    hits.sort(key=lambda h: (-h["estimated_jaccard"], h["pair"]))
    return {
        "doc_count": len(docs),
        "num_perm": num_perm,
        "bands": bands,
        "candidate_buckets_pairs": len(cand_pairs),
        "match_count": len(hits),
        "matches": hits,
    }


def dedupe_memories(
    documents: list[dict[str, Any]],
    method: str = "simhash",
    max_hamming: int = 12,
    min_jaccard: float = 0.55,
    num_perm: int = 64,
    keep_strategy: str = "longest",
    shingle_size: int = 1,
) -> dict[str, Any]:
    """Cluster near-duplicate memories and keep one canonical entry per cluster."""
    if method not in ("simhash", "minhash"):
        raise ValueError("method must be 'simhash' or 'minhash'")
    if keep_strategy not in ("longest", "newest", "highest_score"):
        raise ValueError("keep_strategy must be 'longest', 'newest', or 'highest_score'")
    docs = _normalize_docs(documents, shingle_size=shingle_size)
    n = len(docs)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[max(rx, ry)] = min(rx, ry)

    params = _perm_params(num_perm) if method == "minhash" else []
    sigs = [_minhash_sig(d["shingle_set"], params) for d in docs] if method == "minhash" else []
    edges: list[dict[str, Any]] = []
    for i in range(n):
        for j in range(i + 1, n):
            if method == "simhash":
                dist = _hamming(docs[i]["simhash"], docs[j]["simhash"])
                if dist <= max_hamming:
                    union(i, j)
                    edges.append({"pair": [docs[i]["id"], docs[j]["id"]], "hamming": dist})
            else:
                est = _est_jaccard(sigs[i], sigs[j])
                if est >= min_jaccard:
                    union(i, j)
                    edges.append({"pair": [docs[i]["id"], docs[j]["id"]], "minhash_jaccard": round(est, 4)})

    groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for i, d in enumerate(docs):
        groups[find(i)].append(d)

    def pick_canonical(grp: list[dict[str, Any]]) -> dict[str, Any]:
        if keep_strategy == "newest":
            return max(grp, key=lambda d: (d["timestamp"], len(d["text"]), d["id"]))
        if keep_strategy == "highest_score":
            return max(grp, key=lambda d: (d["score"], len(d["text"]), d["id"]))
        return max(grp, key=lambda d: (len(d["text"]), d["score"], d["id"]))

    kept: list[str] = []
    dropped: list[str] = []
    clusters: list[dict[str, Any]] = []
    for _, grp in sorted(groups.items()):
        winner = pick_canonical(grp)
        kept.append(winner["id"])
        dups = sorted(d["id"] for d in grp if d["id"] != winner["id"])
        dropped.extend(dups)
        clusters.append({
            "canonical_id": winner["id"],
            "duplicate_ids": dups,
            "size": len(grp),
        })

    return {
        "method": method,
        "keep_strategy": keep_strategy,
        "input_count": n,
        "kept_count": len(kept),
        "dropped_count": len(dropped),
        "kept_ids": sorted(kept),
        "dropped_ids": sorted(dropped),
        "matched_pairs": edges,
        "clusters": clusters,
    }


def benchmark_dedupe(
    documents: list[dict[str, Any]],
    exact_threshold: float = 0.5,
    max_hamming: int = 16,
    num_perm: int = 64,
    shingle_size: int = 1,
) -> dict[str, Any]:
    """Benchmark SimHash and MinHash pair detection against exact Jaccard."""
    docs = _normalize_docs(documents, shingle_size=shingle_size)
    params = _perm_params(num_perm)
    sigs = [_minhash_sig(d["shingle_set"], params) for d in docs]

    truth: set[tuple[int, int]] = set()
    sh_pred: set[tuple[int, int]] = set()
    mh_pred: set[tuple[int, int]] = set()
    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            if _exact_jaccard(docs[i]["shingle_set"], docs[j]["shingle_set"]) >= exact_threshold:
                truth.add((i, j))
            if _hamming(docs[i]["simhash"], docs[j]["simhash"]) <= max_hamming:
                sh_pred.add((i, j))
            if _est_jaccard(sigs[i], sigs[j]) >= exact_threshold:
                mh_pred.add((i, j))

    def prf(pred: set[tuple[int, int]]) -> dict[str, Any]:
        tp = len(pred.intersection(truth))
        prec = (tp / len(pred)) if pred else (1.0 if not truth else 0.0)
        rec = (tp / len(truth)) if truth else 1.0
        f1 = ((2 * prec * rec) / (prec + rec)) if (prec + rec) > 0 else 0.0
        return {"predicted": len(pred), "tp": tp, "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)}

    return {
        "doc_count": len(docs),
        "exact_duplicate_pairs": len(truth),
        "simhash": prf(sh_pred),
        "minhash": prf(mh_pred),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_simhash":
            result = compute_simhash(args["texts"], shingle_size=int(args.get("shingle_size", 2)))
        elif tool_name == "compare_pair":
            result = compare_pair(
                args["left"],
                args["right"],
                num_perm=int(args.get("num_perm", 64)),
                shingle_size=int(args.get("shingle_size", 2)),
            )
        elif tool_name == "minhash_lsh_pairs":
            result = minhash_lsh_pairs(
                args["documents"],
                num_perm=int(args.get("num_perm", 64)),
                bands=int(args.get("bands", 16)),
                min_jaccard=float(args.get("min_jaccard", 0.5)),
                shingle_size=int(args.get("shingle_size", 2)),
            )
        elif tool_name == "dedupe_memories":
            result = dedupe_memories(
                args["documents"],
                method=str(args.get("method", "simhash")),
                max_hamming=int(args.get("max_hamming", 12)),
                min_jaccard=float(args.get("min_jaccard", 0.55)),
                num_perm=int(args.get("num_perm", 64)),
                keep_strategy=str(args.get("keep_strategy", "longest")),
                shingle_size=int(args.get("shingle_size", 1)),
            )
        elif tool_name == "benchmark_dedupe":
            result = benchmark_dedupe(
                args["documents"],
                exact_threshold=float(args.get("exact_threshold", 0.5)),
                max_hamming=int(args.get("max_hamming", 16)),
                num_perm=int(args.get("num_perm", 64)),
                shingle_size=int(args.get("shingle_size", 1)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SimHash and MinHash near-duplicate detector")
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
