"""Pure-Python MinHash LSH banding (b x r S-curve) optimizer and evaluator."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-minhash-lsh-band"

_MERSENNE_PRIME = (1 << 61) - 1
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "s_curve_stats",
        "description": "Compute S-curve collision probabilities P = 1 - (1 - s^r)^b, threshold, and FP/FN areas.",
        "parameters": {
            "type": "object",
            "properties": {
                "bands": {"type": "integer"},
                "rows": {"type": "integer"},
                "threshold": {"type": "number", "default": 0.5},
                "steps": {"type": "integer", "default": 10},
            },
            "required": ["bands", "rows"],
        },
    },
    {
        "name": "optimize_banding",
        "description": "Find optimal (bands, rows) minimizing weighted FP+FN error at a target Jaccard threshold.",
        "parameters": {
            "type": "object",
            "properties": {
                "target_threshold": {"type": "number"},
                "max_hashes": {"type": "integer", "default": 128},
                "fp_weight": {"type": "number", "default": 1.0},
                "fn_weight": {"type": "number", "default": 1.0},
            },
            "required": ["target_threshold"],
        },
    },
    {
        "name": "minhash_signatures",
        "description": "Compute MinHash signatures over EN/CJK documents and evaluate pairwise Jaccard MAE.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "num_hashes": {"type": "integer", "default": 64},
                "shingle_k": {"type": "integer", "default": 3},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "find_candidate_pairs",
        "description": "Execute real (b, r) LSH banding over MinHash signatures and score precision/recall.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "bands": {"type": "integer", "default": 16},
                "rows": {"type": "integer", "default": 4},
                "true_threshold": {"type": "number", "default": 0.5},
                "shingle_k": {"type": "integer", "default": 3},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "compare_configs",
        "description": "Compare multiple (bands, rows) configurations at a target threshold.",
        "parameters": {
            "type": "object",
            "properties": {
                "configs": {"type": "array", "description": "List of {bands, rows} objects."},
                "threshold": {"type": "number", "default": 0.5},
            },
            "required": ["configs"],
        },
    },
]


def _collision_prob(s: float, b: int, r: int) -> float:
    return 1.0 - math.pow(1.0 - math.pow(max(0.0, min(1.0, s)), r), b)


def _banding_metrics(b: int, r: int, threshold: float, fp_w: float = 1.0, fn_w: float = 1.0) -> dict[str, Any]:
    if b < 1 or r < 1:
        raise ValueError("bands and rows must be >= 1")
    if not (0.0 < threshold < 1.0):
        raise ValueError("threshold must be in (0, 1)")
    n_grid = 200
    dx = 1.0 / n_grid
    fp_area = 0.0
    fn_area = 0.0
    for i in range(n_grid):
        s = (i + 0.5) * dx
        p = _collision_prob(s, b, r)
        if s < threshold:
            fp_area += p * dx
        else:
            fn_area += (1.0 - p) * dx
    approx_t = math.pow(1.0 / float(b), 1.0 / float(r))
    weighted_err = fp_w * fp_area + fn_w * fn_area
    return {
        "bands": b,
        "rows": r,
        "num_hashes": b * r,
        "approx_threshold": round(approx_t, 4),
        "p_at_threshold": round(_collision_prob(threshold, b, r), 4),
        "fp_area": round(fp_area, 5),
        "fn_area": round(fn_area, 5),
        "weighted_error": round(weighted_err, 5),
    }


def _shingle_set(text: str, k: int) -> set[str]:
    lowered = text.casefold().strip()
    compact = " ".join(_TOKEN_RE.findall(lowered))
    if not compact:
        return set()
    if len(compact) <= k:
        return {compact}
    return {compact[i:i + k] for i in range(len(compact) - k + 1)}


def _hash_shingle(shingle: str) -> int:
    d = hashlib.sha256(shingle.encode("utf-8")).digest()
    return int.from_bytes(d[:8], "big") % _MERSENNE_PRIME


def _compute_minhash(docs: list[dict[str, str]], num_hashes: int, shingle_k: int, seed: int) -> tuple[dict[str, list[int]], dict[str, set[str]]]:
    rng = random.Random(seed)
    coeffs = [(rng.randrange(1, _MERSENNE_PRIME), rng.randrange(0, _MERSENNE_PRIME)) for _ in range(num_hashes)]
    shingles_map: dict[str, set[str]] = {}
    sigs: dict[str, list[int]] = {}
    for d in docs:
        ss = _shingle_set(d["text"], shingle_k)
        shingles_map[d["id"]] = ss
        if not ss:
            sigs[d["id"]] = [_MERSENNE_PRIME] * num_hashes
            continue
        hashed = [_hash_shingle(s) for s in ss]
        sigs[d["id"]] = [min((a * h + c) % _MERSENNE_PRIME for h in hashed) for a, c in coeffs]
    return sigs, shingles_map


def _normalize_docs(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list) or len(raw) < 2:
        raise ValueError("documents must be a list of at least 2 {id, text} objects")
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for idx, d in enumerate(raw):
        if not isinstance(d, dict):
            raise ValueError(f"documents[{idx}] must be an object")
        did = str(d.get("id", f"d_{idx}")).strip()
        if not did or did in seen:
            raise ValueError(f"invalid or duplicate doc id at index {idx}")
        seen.add(did)
        out.append({"id": did, "text": str(d.get("text", ""))})
    return out


def _exact_jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def _tool_s_curve_stats(args: dict[str, Any]) -> dict[str, Any]:
    b, r = int(args["bands"]), int(args["rows"])
    t = float(args.get("threshold", 0.5))
    steps = max(2, int(args.get("steps", 10)))
    metrics = _banding_metrics(b, r, t)
    curve = [
        {"similarity": round(i / float(steps), 4), "collision_prob": round(_collision_prob(i / float(steps), b, r), 5)}
        for i in range(steps + 1)
    ]
    return {**metrics, "curve": curve}


def _tool_optimize_banding(args: dict[str, Any]) -> dict[str, Any]:
    t = float(args["target_threshold"])
    max_h = max(4, int(args.get("max_hashes", 128)))
    fp_w = float(args.get("fp_weight", 1.0))
    fn_w = float(args.get("fn_weight", 1.0))
    cands = []
    for b in range(1, max_h + 1):
        max_r = max_h // b
        if max_r < 1:
            break
        # Check the largest r fitting budget plus r-1 for tighter threshold fit.
        for r in range(1, max_r + 1):
            if b * r < max(1, int(max_h * 0.7)):
                continue
            cands.append(_banding_metrics(b, r, t, fp_w, fn_w))
    cands.sort(key=lambda x: (x["weighted_error"], abs(x["approx_threshold"] - t), x["num_hashes"]))
    return {"target_threshold": t, "max_hashes": max_h, "best": cands[0], "top_candidates": cands[:5]}


def _tool_minhash_signatures(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_docs(args.get("documents"))
    num_h = max(8, int(args.get("num_hashes", 64)))
    sh_k = max(1, int(args.get("shingle_k", 3)))
    seed = int(args.get("seed", 42))
    sigs, sh_map = _compute_minhash(docs, num_h, sh_k, seed)

    pairs = []
    abs_errs = []
    ids = [d["id"] for d in docs]
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            est_j = sum(1 for x, y in zip(sigs[a], sigs[b]) if x == y) / float(num_h)
            ex_j = _exact_jaccard(sh_map[a], sh_map[b])
            err = abs(est_j - ex_j)
            abs_errs.append(err)
            pairs.append({"doc_a": a, "doc_b": b, "estimated_jaccard": round(est_j, 4), "exact_jaccard": round(ex_j, 4), "abs_error": round(err, 4)})
    mae = round(sum(abs_errs) / float(max(1, len(abs_errs))), 4)
    return {"doc_count": len(docs), "num_hashes": num_h, "mae": mae, "pairs": pairs}


def _tool_find_candidate_pairs(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_docs(args.get("documents"))
    b = max(1, int(args.get("bands", 16)))
    r = max(1, int(args.get("rows", 4)))
    true_t = float(args.get("true_threshold", 0.5))
    sh_k = max(1, int(args.get("shingle_k", 3)))
    seed = int(args.get("seed", 42))

    sigs, sh_map = _compute_minhash(docs, b * r, sh_k, seed)
    candidates: set[tuple[str, str]] = set()
    for band_i in range(b):
        buckets: dict[tuple[int, ...], list[str]] = defaultdict(list)
        start = band_i * r
        for did, sig in sigs.items():
            buckets[tuple(sig[start:start + r])].append(did)
        for members in buckets.values():
            if len(members) > 1:
                ordered = sorted(members)
                for i in range(len(ordered)):
                    for j in range(i + 1, len(ordered)):
                        candidates.add((ordered[i], ordered[j]))

    ids = sorted(d["id"] for d in docs)
    true_pos = {
        (ids[i], ids[j])
        for i in range(len(ids))
        for j in range(i + 1, len(ids))
        if _exact_jaccard(sh_map[ids[i]], sh_map[ids[j]]) >= true_t
    }
    tp = len(candidates & true_pos)
    fp = len(candidates - true_pos)
    fn = len(true_pos - candidates)
    precision = round(tp / float(max(1, tp + fp)), 4) if candidates else (1.0 if not true_pos else 0.0)
    recall = round(tp / float(max(1, tp + fn)), 4) if true_pos else 1.0
    return {
        "bands": b,
        "rows": r,
        "true_threshold": true_t,
        "candidate_count": len(candidates),
        "true_positive_count": len(true_pos),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "candidates": [{"doc_a": a, "doc_b": b_id} for a, b_id in sorted(candidates)],
    }


def _tool_compare_configs(args: dict[str, Any]) -> dict[str, Any]:
    configs = args.get("configs")
    if not isinstance(configs, list) or not configs:
        raise ValueError("configs must be a non-empty list of {bands, rows}")
    threshold = float(args.get("threshold", 0.5))
    rows = [_banding_metrics(int(c["bands"]), int(c["rows"]), threshold) for c in configs]
    rows.sort(key=lambda x: x["weighted_error"])
    return {"threshold": threshold, "best": rows[0], "results": rows}


_HANDLERS = {
    "s_curve_stats": _tool_s_curve_stats,
    "optimize_banding": _tool_optimize_banding,
    "minhash_signatures": _tool_minhash_signatures,
    "find_candidate_pairs": _tool_find_candidate_pairs,
    "compare_configs": _tool_compare_configs,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MinHash LSH Banding Optimizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
