"""Failure-mode taxonomy bucketer, token-Jaccard error clusterer, and Pareto fix-priority planner."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import itertools
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-eval-error-bucket"

DEFAULT_TAXONOMY: dict[str, list[str]] = {
    "format_json": [r"\bjson\b", r"parse error", r"invalid schema", r"missing key", r"格式错误"],
    "timeout_latency": [r"\btimeout\b", r"timed out", r"deadline exceeded", r"超时"],
    "hallucination_citation": [r"hallucinat", r"ungrounded", r"wrong cite", r"fabricated", r"幻觉", r"无依据"],
    "tool_call_error": [r"tool error", r"invalid arg", r"unknown tool", r"missing required", r"工具调用"],
    "refusal_safety": [r"refus", r"policy block", r"cannot comply", r"安全拦截", r"拒答"],
    "truncation_length": [r"truncat", r"max_tokens", r"context length", r"token limit", r"截断"],
    "logic_reasoning": [r"wrong answer", r"mismatch", r"calculation", r"off by", r"逻辑错误"],
}

REMEDIATION_HINTS: dict[str, str] = {
    "format_json": "Tighten structured-output schema instructions and add repair-retry guard.",
    "timeout_latency": "Reduce tool fan-out latency, enable caching, or raise per-step deadline.",
    "hallucination_citation": "Enforce source-grounded citation checks and tighten abstention rules.",
    "tool_call_error": "Clarify tool parameter descriptions and validate arguments before dispatch.",
    "refusal_safety": "Refine policy boundary examples to lower false-positive refusals.",
    "truncation_length": "Trim context packing and increase reserved output-token headroom.",
    "logic_reasoning": "Add targeted few-shot demonstrations or step-verification prompts.",
    "other": "Inspect top n-gram error cluster manually and add a taxonomy rule.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "bucket_failures",
        "description": "Classify failed benchmark records into failure-mode buckets with Pareto cumulative shares.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "failures": {"type": "array", "items": {"type": "object"}},
                "custom_taxonomy": {"type": "object"},
                "max_samples_per_bucket": {"type": "integer", "default": 5},
            },
            "required": ["failures"],
        },
    },
    {
        "name": "cluster_error_texts",
        "description": "Cluster similar error strings using normalized token-Jaccard similarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "failures": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number", "default": 0.45},
            },
            "required": ["failures"],
        },
    },
    {
        "name": "diff_error_profiles",
        "description": "Compare failure-mode bucket counts between baseline and candidate runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_failures": {"type": "array", "items": {"type": "object"}},
                "candidate_failures": {"type": "array", "items": {"type": "object"}},
                "custom_taxonomy": {"type": "object"},
            },
            "required": ["baseline_failures", "candidate_failures"],
        },
    },
    {
        "name": "build_fix_roadmap",
        "description": "Generate a Pareto-ranked remediation roadmap covering target share of failures.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "failures": {"type": "array", "items": {"type": "object"}},
                "target_coverage": {"type": "number", "default": 0.8},
                "custom_taxonomy": {"type": "object"},
            },
            "required": ["failures"],
        },
    },
]


def _normalize_failures(failures: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(failures, list) or not failures:
        raise ValueError("failures must be a non-empty list")
    out: list[dict[str, str]] = []
    for idx, raw in enumerate(failures):
        if isinstance(raw, str):
            out.append({"id": f"f-{idx + 1}", "error": raw, "tag": ""})
        elif isinstance(raw, dict):
            out.append({
                "id": str(raw.get("id", f"f-{idx + 1}")),
                "error": str(raw.get("error", raw.get("message", ""))),
                "tag": str(raw.get("tag", raw.get("category", ""))),
            })
        else:
            raise ValueError(f"failure at index {idx} must be a dict or string")
    return out


def _merge_taxonomy(custom: dict[str, Any] | None) -> dict[str, list[str]]:
    tax = {k: list(v) for k, v in DEFAULT_TAXONOMY.items()}
    if isinstance(custom, dict):
        for bucket, pats in custom.items():
            if isinstance(pats, list):
                tax[str(bucket)] = [str(p) for p in pats]
    return tax


def _classify_item(item: dict[str, str], taxonomy: dict[str, list[str]]) -> str:
    if item["tag"] and item["tag"] in taxonomy:
        return item["tag"]
    haystack = f"{item['tag']} {item['error']}"
    for bucket, patterns in taxonomy.items():
        for pat in patterns:
            if re.search(pat, haystack, flags=re.IGNORECASE):
                return bucket
    return item["tag"].strip().lower() if item["tag"].strip() else "other"


def bucket_failures(
    failures: list[dict[str, Any]],
    custom_taxonomy: dict[str, Any] | None = None,
    max_samples_per_bucket: int = 5,
) -> dict[str, Any]:
    """Bucket failures by taxonomy rules and compute Pareto cumulative percentages."""
    norm = _normalize_failures(failures)
    tax = _merge_taxonomy(custom_taxonomy)
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for item in norm:
        groups[_classify_item(item, tax)].append(item)

    total = len(norm)
    ranked_keys = sorted(groups.keys(), key=lambda k: (-len(groups[k]), k))
    cum = 0
    buckets: list[dict[str, Any]] = []
    cap = max(1, int(max_samples_per_bucket))
    for key in ranked_keys:
        items = groups[key]
        cnt = len(items)
        cum += cnt
        buckets.append({
            "bucket": key,
            "count": cnt,
            "share_pct": round((cnt / total) * 100.0, 2),
            "cumulative_pct": round((cum / total) * 100.0, 2),
            "sample_ids": [i["id"] for i in items[:cap]],
            "sample_error": items[0]["error"][:120],
        })

    return {
        "plugin_id": PLUGIN_ID,
        "total_failures": total,
        "bucket_count": len(buckets),
        "top_bucket": buckets[0]["bucket"],
        "buckets": buckets,
    }


def _error_tokens(text: str) -> set[str]:
    low = re.sub(r"\b\d+\b", "<num>", text.lower())
    latin = re.findall(r"[a-z<>]+", low)
    cjk = re.findall(r"[\u4e00-\u9fff]", low)
    return set(latin + cjk)


def cluster_error_texts(
    failures: list[dict[str, Any]],
    similarity_threshold: float = 0.45,
) -> dict[str, Any]:
    """Cluster similar error texts using union-find on normalized token Jaccard similarity."""
    norm = _normalize_failures(failures)
    thresh = max(0.1, min(1.0, float(similarity_threshold)))
    tok_sets = [_error_tokens(it["error"]) for it in norm]
    parent = list(range(len(norm)))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j in itertools.combinations(range(len(norm)), 2):
        sa, sb = tok_sets[i], tok_sets[j]
        union = sa | sb
        if not union:
            continue
        if (len(sa & sb) / len(union)) >= thresh:
            ri, rj = _find(i), _find(j)
            if ri != rj:
                parent[rj] = ri

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(norm)):
        groups[_find(i)].append(i)

    clusters: list[dict[str, Any]] = []
    for members in groups.values():
        common = Counter()
        for idx in members:
            common.update(tok_sets[idx])
        top_terms = [t for t, _ in common.most_common(5)]
        clusters.append({
            "size": len(members),
            "representative_id": norm[members[0]]["id"],
            "representative_error": norm[members[0]]["error"][:120],
            "member_ids": [norm[idx]["id"] for idx in members],
            "signature_terms": top_terms,
        })
    clusters.sort(key=lambda c: (-c["size"], c["representative_id"]))
    for idx, cl in enumerate(clusters, start=1):
        cl["cluster_id"] = idx
    return {
        "plugin_id": PLUGIN_ID,
        "total_failures": len(norm),
        "cluster_count": len(clusters),
        "similarity_threshold": thresh,
        "clusters": clusters,
    }


def diff_error_profiles(
    baseline_failures: list[dict[str, Any]],
    candidate_failures: list[dict[str, Any]],
    custom_taxonomy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Diff failure-mode bucket counts between baseline and candidate runs."""
    base = bucket_failures(baseline_failures, custom_taxonomy=custom_taxonomy)
    cand = bucket_failures(candidate_failures, custom_taxonomy=custom_taxonomy)
    b_map = {b["bucket"]: b["count"] for b in base["buckets"]}
    c_map = {b["bucket"]: b["count"] for b in cand["buckets"]}
    all_keys = sorted(set(b_map) | set(c_map))
    diffs = [
        {"bucket": k, "baseline": b_map.get(k, 0), "candidate": c_map.get(k, 0), "delta": c_map.get(k, 0) - b_map.get(k, 0)}
        for k in all_keys
    ]
    diffs.sort(key=lambda d: (-d["delta"], d["bucket"]))
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_total": base["total_failures"],
        "candidate_total": cand["total_failures"],
        "total_delta": cand["total_failures"] - base["total_failures"],
        "bucket_diffs": diffs,
    }


def build_fix_roadmap(
    failures: list[dict[str, Any]],
    target_coverage: float = 0.8,
    custom_taxonomy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a prioritized Pareto fix roadmap reaching target_coverage of failures."""
    bucketed = bucket_failures(failures, custom_taxonomy=custom_taxonomy)
    goal = max(0.1, min(1.0, float(target_coverage))) * 100.0
    actions: list[dict[str, Any]] = []
    covered = 0.0
    for idx, b in enumerate(bucketed["buckets"], start=1):
        actions.append({
            "priority": idx,
            "bucket": b["bucket"],
            "count": b["count"],
            "share_pct": b["share_pct"],
            "cumulative_pct": b["cumulative_pct"],
            "recommended_action": REMEDIATION_HINTS.get(b["bucket"], REMEDIATION_HINTS["other"]),
        })
        covered = b["cumulative_pct"]
        if covered >= goal:
            break
    return {
        "plugin_id": PLUGIN_ID,
        "total_failures": bucketed["total_failures"],
        "target_coverage_pct": round(goal, 1),
        "achieved_coverage_pct": covered,
        "action_count": len(actions),
        "roadmap": actions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "bucket_failures":
        return bucket_failures(
            failures=args["failures"],
            custom_taxonomy=args.get("custom_taxonomy"),
            max_samples_per_bucket=int(args.get("max_samples_per_bucket", 5)),
        )
    if name == "cluster_error_texts":
        return cluster_error_texts(
            failures=args["failures"],
            similarity_threshold=float(args.get("similarity_threshold", 0.45)),
        )
    if name == "diff_error_profiles":
        return diff_error_profiles(
            baseline_failures=args["baseline_failures"],
            candidate_failures=args["candidate_failures"],
            custom_taxonomy=args.get("custom_taxonomy"),
        )
    if name == "build_fix_roadmap":
        return build_fix_roadmap(
            failures=args["failures"],
            target_coverage=float(args.get("target_coverage", 0.8)),
            custom_taxonomy=args.get("custom_taxonomy"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Failure-Mode Taxonomy & Error Cluster Lab CLI")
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
