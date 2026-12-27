"""Pure-stdlib near-duplicate plugin detector using char-trigram and token Jaccard similarity."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-dupe-scan"

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]{2}")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_duplicate_plugins",
        "description": "Scan a plugin catalog for exact, high-overlap, and moderate-overlap near-duplicate pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "compare_plugin_pair",
        "description": "Compute field-by-field char-trigram and token Jaccard similarity between two plugins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugin_a": {"type": "object"},
                "plugin_b": {"type": "object"},
            },
            "required": ["plugin_a", "plugin_b"],
        },
    },
    {
        "name": "cluster_overlapping_plugins",
        "description": "Group overlapping plugin pairs into connected components via union-find.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "check_new_plugin_collision",
        "description": "Screen one candidate plugin against an existing catalog for potential duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidate": {"type": "object"},
                "catalog": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number"},
            },
            "required": ["candidate", "catalog"],
        },
    },
    {
        "name": "render_dupe_scan_report",
        "description": "Render a Markdown duplicate-scan summary with flagged pairs and clusters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number"},
                "title": {"type": "string"},
            },
            "required": ["catalog"],
        },
    },
]


def _pid(entry: dict[str, Any]) -> str:
    return str(entry.get("id") or entry.get("slug") or "unknown")


def _char_trigrams(text: str) -> set[str]:
    clean = re.sub(r"\s+", " ", text.strip().lower())
    if not clean:
        return set()
    if len(clean) < 3:
        return {clean}
    return {clean[i : i + 3] for i in range(len(clean) - 2)}


def _word_tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def compare_plugin_pair(plugin_a: dict[str, Any], plugin_b: dict[str, Any]) -> dict[str, Any]:
    """Compute weighted field-by-field similarity between two plugin entries."""
    if not isinstance(plugin_a, dict) or not isinstance(plugin_b, dict):
        raise ValueError("Both plugin records must be objects")
    slug_a = str(plugin_a.get("slug", "")).strip().lower()
    slug_b = str(plugin_b.get("slug", "")).strip().lower()
    slug_sim = 1.0 if (slug_a and slug_a == slug_b) else _jaccard(_char_trigrams(slug_a), _char_trigrams(slug_b))

    name_a = f"{plugin_a.get('name_en', '')} {plugin_a.get('name_zh', '')}".strip()
    name_b = f"{plugin_b.get('name_en', '')} {plugin_b.get('name_zh', '')}".strip()
    name_sim = _jaccard(_char_trigrams(name_a), _char_trigrams(name_b))

    sum_a = f"{plugin_a.get('summary_en', '')} {plugin_a.get('summary_zh', '')}".strip()
    sum_b = f"{plugin_b.get('summary_en', '')} {plugin_b.get('summary_zh', '')}".strip()
    sum_tok_a, sum_tok_b = _word_tokens(sum_a), _word_tokens(sum_b)
    sum_sim = _jaccard(sum_tok_a, sum_tok_b)

    tags_a = {str(t).strip().lower() for t in (plugin_a.get("intent_tags") or []) if str(t).strip()}
    tags_b = {str(t).strip().lower() for t in (plugin_b.get("intent_tags") or []) if str(t).strip()}
    tag_sim = _jaccard(tags_a, tags_b)

    overall = slug_sim * 0.30 + name_sim * 0.20 + sum_sim * 0.25 + tag_sim * 0.25
    if slug_a and slug_a == slug_b:
        label = "exact_duplicate"
    elif overall >= 0.65:
        label = "high_overlap"
    elif overall >= 0.40:
        label = "moderate_overlap"
    else:
        label = "distinct"

    return {
        "plugin_a": _pid(plugin_a),
        "plugin_b": _pid(plugin_b),
        "overall_similarity": round(overall, 4),
        "classification": label,
        "slug_similarity": round(slug_sim, 4),
        "name_similarity": round(name_sim, 4),
        "summary_similarity": round(sum_sim, 4),
        "tag_similarity": round(tag_sim, 4),
        "shared_tags": sorted(tags_a & tags_b),
        "shared_summary_tokens": sorted(sum_tok_a & sum_tok_b)[:10],
    }


def scan_duplicate_plugins(
    catalog: list[dict[str, Any]],
    threshold: float = 0.45,
) -> dict[str, Any]:
    """Pairwise scan a catalog for near-duplicate plugins."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    thresh = max(0.1, min(1.0, float(threshold)))
    pairs: list[dict[str, Any]] = []

    for i in range(len(catalog)):
        for j in range(i + 1, len(catalog)):
            cmp_res = compare_plugin_pair(catalog[i], catalog[j])
            if cmp_res["classification"] == "exact_duplicate" or cmp_res["overall_similarity"] >= thresh:
                pairs.append(cmp_res)

    pairs.sort(key=lambda p: -p["overall_similarity"])
    return {
        "catalog_size": len(catalog),
        "threshold": thresh,
        "flagged_pair_count": len(pairs),
        "pairs": pairs,
    }


def cluster_overlapping_plugins(
    catalog: list[dict[str, Any]],
    threshold: float = 0.45,
) -> dict[str, Any]:
    """Cluster overlapping plugins into connected components using union-find."""
    scan = scan_duplicate_plugins(catalog, threshold=threshold)
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for pair in scan["pairs"]:
        union(pair["plugin_a"], pair["plugin_b"])

    groups: dict[str, list[str]] = {}
    for node in sorted(parent):
        groups.setdefault(find(node), []).append(node)

    clusters = [
        {"size": len(members), "members": sorted(members)}
        for members in groups.values()
        if len(members) > 1
    ]
    clusters.sort(key=lambda c: (-c["size"], c["members"][0]))
    return {
        "threshold": threshold,
        "cluster_count": len(clusters),
        "clusters": clusters,
    }


def check_new_plugin_collision(
    candidate: dict[str, Any],
    catalog: list[dict[str, Any]],
    threshold: float = 0.45,
) -> dict[str, Any]:
    """Screen one candidate plugin against an existing catalog."""
    if not isinstance(candidate, dict) or not isinstance(catalog, list):
        raise ValueError("candidate must be an object and catalog must be a list")
    matches: list[dict[str, Any]] = []
    for existing in catalog:
        cmp_res = compare_plugin_pair(candidate, existing)
        if cmp_res["classification"] == "exact_duplicate" or cmp_res["overall_similarity"] >= threshold:
            matches.append(cmp_res)
    matches.sort(key=lambda m: -m["overall_similarity"])
    return {
        "candidate_id": _pid(candidate),
        "has_collision": len(matches) > 0,
        "match_count": len(matches),
        "matches": matches,
    }


def render_dupe_scan_report(
    catalog: list[dict[str, Any]],
    threshold: float = 0.45,
    title: str = "Catalog Duplicate Scan Report",
) -> dict[str, Any]:
    """Render Markdown duplicate scan summary."""
    scan = scan_duplicate_plugins(catalog, threshold=threshold)
    clusters = cluster_overlapping_plugins(catalog, threshold=threshold)
    lines = [
        f"# {title}",
        "",
        f"- Catalog Size: {scan['catalog_size']} | Threshold: {threshold} | Flagged Pairs: {scan['flagged_pair_count']} | Clusters: {clusters['cluster_count']}",
    ]
    if scan["pairs"]:
        lines.append("")
        lines.append("| Plugin A | Plugin B | Similarity | Class | Shared Tags |")
        lines.append("| --- | --- | --- | --- | --- |")
        for p in scan["pairs"]:
            tags = ", ".join(p["shared_tags"]) or "-"
            lines.append(f"| `{p['plugin_a']}` | `{p['plugin_b']}` | {p['overall_similarity']} | `{p['classification']}` | {tags} |")
    else:
        lines.append("")
        lines.append("_No duplicate plugin candidates detected._")

    return {
        "title": title,
        "flagged_pair_count": scan["flagged_pair_count"],
        "cluster_count": clusters["cluster_count"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "scan_duplicate_plugins":
            res = scan_duplicate_plugins(args["catalog"], threshold=float(args.get("threshold", 0.45)))
        elif tool_name == "compare_plugin_pair":
            res = compare_plugin_pair(args["plugin_a"], args["plugin_b"])
        elif tool_name == "cluster_overlapping_plugins":
            res = cluster_overlapping_plugins(args["catalog"], threshold=float(args.get("threshold", 0.45)))
        elif tool_name == "check_new_plugin_collision":
            res = check_new_plugin_collision(
                args["candidate"],
                args["catalog"],
                threshold=float(args.get("threshold", 0.45)),
            )
        elif tool_name == "render_dupe_scan_report":
            res = render_dupe_scan_report(
                args["catalog"],
                threshold=float(args.get("threshold", 0.45)),
                title=str(args.get("title", "Catalog Duplicate Scan Report")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Near-duplicate plugin detector")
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
