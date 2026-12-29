"""Catalog intent_tags co-occurrence network analyzer.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import Counter, deque
from difflib import SequenceMatcher
from itertools import combinations
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-registry-tag-graph"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_tag_cooccurrence",
        "description": "Compute tag frequencies, co-occurrence edges, Jaccard similarity, and PMI scores.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "min_count": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "recommend_related_plugins",
        "description": "Recommend related plugins using IDF-weighted tag overlap.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "plugin_id": {"type": "string"},
                "seed_tags": {"type": "array"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "detect_orphan_tags",
        "description": "Identify single-use orphan tags, near-duplicate spellings, and untagged plugins.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "max_orphan_count": {"type": "integer"},
                "similarity_threshold": {"type": "number"},
            },
        },
    },
    {
        "name": "cluster_bundle_themes",
        "description": "Cluster strongly co-occurring tags into candidate marketplace bundle themes.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "min_jaccard": {"type": "number"},
                "min_cooccurrence": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_tag_graph_report",
        "description": "Render a Markdown tag co-occurrence, orphan, and bundle theme report.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "title": {"type": "string"},
                "min_jaccard": {"type": "number"},
            },
        },
    },
]


def _normalize_plugins(raw_plugins: Any) -> list[tuple[str, list[str]]]:
    if not isinstance(raw_plugins, list):
        raise ValueError("'plugins' must be a list.")
    normalized: list[tuple[str, list[str]]] = []
    for idx, entry in enumerate(raw_plugins):
        if not isinstance(entry, dict):
            raise ValueError(f"Plugin entry #{idx} must be an object.")
        pid = str(entry.get("id") or entry.get("slug") or "").strip()
        if not pid:
            raise ValueError(f"Plugin entry #{idx} requires 'id' or 'slug'.")
        raw_tags = entry.get("intent_tags") if "intent_tags" in entry else entry.get("tags", [])
        if not isinstance(raw_tags, list):
            raise ValueError(f"Plugin {pid!r} tags must be a list.")
        unique_tags: list[str] = []
        seen: set[str] = set()
        for raw_tag in raw_tags:
            tag = str(raw_tag).strip().lower()
            if tag and tag not in seen:
                seen.add(tag)
                unique_tags.append(tag)
        normalized.append((pid, sorted(unique_tags)))
    return normalized


def _compute_stats(plugins: list[tuple[str, list[str]]]) -> tuple[Counter[str], Counter[tuple[str, str]], dict[str, set[str]]]:
    tag_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    tag_to_plugins: dict[str, set[str]] = {}
    for pid, tags in plugins:
        for tag in tags:
            tag_counts[tag] += 1
            tag_to_plugins.setdefault(tag, set()).add(pid)
        for left, right in combinations(tags, 2):
            pair_counts[(left, right)] += 1
    return tag_counts, pair_counts, tag_to_plugins


def _tool_build_tag_cooccurrence(args: dict[str, Any]) -> dict[str, Any]:
    plugins = _normalize_plugins(args.get("plugins"))
    min_count = max(1, int(args.get("min_count", 1)))
    top_k = max(1, int(args.get("top_k", 20)))
    n_plugins = max(1, len(plugins))
    tag_counts, pair_counts, _ = _compute_stats(plugins)

    edges: list[dict[str, Any]] = []
    for (left, right), count in pair_counts.items():
        if count < min_count:
            continue
        union_size = tag_counts[left] + tag_counts[right] - count
        jaccard = count / max(1, union_size)
        p_xy = count / n_plugins
        p_x = tag_counts[left] / n_plugins
        p_y = tag_counts[right] / n_plugins
        pmi = math.log2(p_xy / max(1e-12, p_x * p_y))
        edges.append(
            {
                "source": left,
                "target": right,
                "count": count,
                "jaccard": round(jaccard, 4),
                "pmi": round(pmi, 4),
            }
        )
    edges.sort(key=lambda e: (-e["count"], -e["jaccard"], e["source"], e["target"]))
    return {
        "plugin_count": len(plugins),
        "unique_tags": len(tag_counts),
        "tag_counts": dict(tag_counts.most_common()),
        "edges": edges[:top_k],
        "total_edges": len(edges),
    }


def _tool_recommend_related_plugins(args: dict[str, Any]) -> dict[str, Any]:
    plugins = _normalize_plugins(args.get("plugins"))
    target_id = str(args.get("plugin_id") or "").strip()
    seed_raw = args.get("seed_tags") or []
    top_k = max(1, int(args.get("top_k", 5)))
    tag_counts, _, _ = _compute_stats(plugins)
    n_plugins = max(1, len(plugins))
    by_id = {pid: set(tags) for pid, tags in plugins}

    if target_id:
        if target_id not in by_id:
            raise ValueError(f"Unknown plugin_id: {target_id!r}")
        query_tags = set(by_id[target_id])
    else:
        query_tags = {str(t).strip().lower() for t in seed_raw if str(t).strip()}
    if not query_tags:
        raise ValueError("Provide either 'plugin_id' or non-empty 'seed_tags'.")

    def _idf(tag: str) -> float:
        df = tag_counts.get(tag, 0)
        return math.log((n_plugins + 1.0) / (df + 1.0)) + 1.0

    q_weight = sum(_idf(t) for t in query_tags)
    recs: list[dict[str, Any]] = []
    for pid, tags in plugins:
        if target_id and pid == target_id:
            continue
        tset = set(tags)
        shared = sorted(query_tags & tset)
        if not shared:
            continue
        shared_w = sum(_idf(t) for t in shared)
        union_w = sum(_idf(t) for t in (query_tags | tset))
        score = shared_w / max(1e-9, union_w)
        recall = shared_w / max(1e-9, q_weight)
        recs.append(
            {
                "plugin_id": pid,
                "score": round(score, 4),
                "query_recall": round(recall, 4),
                "shared_tags": shared,
                "suggested_extra_tags": sorted(tset - query_tags),
            }
        )
    recs.sort(key=lambda r: (-r["score"], -len(r["shared_tags"]), r["plugin_id"]))
    return {
        "query_tags": sorted(query_tags),
        "recommendations": recs[:top_k],
        "total_matches": len(recs),
    }


def _tool_detect_orphan_tags(args: dict[str, Any]) -> dict[str, Any]:
    plugins = _normalize_plugins(args.get("plugins"))
    max_orphan = max(1, int(args.get("max_orphan_count", 1)))
    sim_threshold = float(args.get("similarity_threshold", 0.82))
    tag_counts, _, tag_to_plugins = _compute_stats(plugins)

    orphans = [
        {"tag": tag, "count": count, "plugins": sorted(tag_to_plugins[tag])}
        for tag, count in sorted(tag_counts.items())
        if count <= max_orphan
    ]
    untagged = sorted(pid for pid, tags in plugins if not tags)

    all_tags = sorted(tag_counts.keys())
    near_dups: list[dict[str, Any]] = []
    for left, right in combinations(all_tags, 2):
        # Compare canonicalized alpha-numeric forms first, then SequenceMatcher
        l_norm = left.replace("-", "").replace("_", "")
        r_norm = right.replace("-", "").replace("_", "")
        ratio = 1.0 if l_norm == r_norm else SequenceMatcher(None, l_norm, r_norm).ratio()
        if ratio >= sim_threshold:
            near_dups.append({"left": left, "right": right, "similarity": round(ratio, 3)})
    near_dups.sort(key=lambda d: (-d["similarity"], d["left"], d["right"]))

    return {
        "orphan_tags": orphans,
        "near_duplicates": near_dups,
        "untagged_plugins": untagged,
        "summary": {
            "unique_tags": len(tag_counts),
            "orphan_count": len(orphans),
            "near_duplicate_pairs": len(near_dups),
            "untagged_count": len(untagged),
        },
    }


def _tool_cluster_bundle_themes(args: dict[str, Any]) -> dict[str, Any]:
    plugins = _normalize_plugins(args.get("plugins"))
    min_jaccard = float(args.get("min_jaccard", 0.35))
    min_cooc = max(1, int(args.get("min_cooccurrence", 2)))
    tag_counts, pair_counts, tag_to_plugins = _compute_stats(plugins)

    adj: dict[str, set[str]] = {}
    for (left, right), count in pair_counts.items():
        if count < min_cooc:
            continue
        union_size = tag_counts[left] + tag_counts[right] - count
        jaccard = count / max(1, union_size)
        if jaccard >= min_jaccard:
            adj.setdefault(left, set()).add(right)
            adj.setdefault(right, set()).add(left)

    visited: set[str] = set()
    themes: list[dict[str, Any]] = []
    for node in sorted(adj.keys()):
        if node in visited:
            continue
        comp: list[str] = []
        queue: deque[str] = deque([node])
        visited.add(node)
        while queue:
            curr = queue.popleft()
            comp.append(curr)
            for nxt in sorted(adj.get(curr, set())):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        comp.sort()
        covered_plugins: set[str] = set()
        for tag in comp:
            covered_plugins.update(tag_to_plugins.get(tag, set()))
        anchor = max(comp, key=lambda t: (tag_counts[t], t))
        themes.append(
            {
                "theme_id": f"bundle-{anchor}",
                "anchor_tag": anchor,
                "tags": comp,
                "plugin_ids": sorted(covered_plugins),
                "plugin_count": len(covered_plugins),
            }
        )
    themes.sort(key=lambda th: (-th["plugin_count"], -len(th["tags"]), th["theme_id"]))
    return {
        "themes": themes,
        "summary": {
            "theme_count": len(themes),
            "clustered_tag_count": sum(len(t["tags"]) for t in themes),
        },
    }


def _tool_render_tag_graph_report(args: dict[str, Any]) -> dict[str, Any]:
    cooc = _tool_build_tag_cooccurrence({"plugins": args.get("plugins"), "top_k": 10})
    orphans = _tool_detect_orphan_tags({"plugins": args.get("plugins")})
    themes = _tool_cluster_bundle_themes(
        {"plugins": args.get("plugins"), "min_jaccard": args.get("min_jaccard", 0.35)}
    )
    title = str(args.get("title") or "Registry Tag Graph Report").strip()
    lines = [
        f"# {title}",
        "",
        f"- Plugins: **{cooc['plugin_count']}** | Unique tags: **{cooc['unique_tags']}** | Co-occurrence edges: **{cooc['total_edges']}**",
        f"- Orphan tags: **{orphans['summary']['orphan_count']}** | Near-duplicate pairs: **{orphans['summary']['near_duplicate_pairs']}**",
        f"- Bundle themes: **{themes['summary']['theme_count']}**",
        "",
        "## Top Co-Occurring Tag Pairs",
        "",
    ]
    if cooc["edges"]:
        for edge in cooc["edges"][:5]:
            lines.append(
                f"- `{edge['source']}` + `{edge['target']}`: count **{edge['count']}**, jaccard `{edge['jaccard']}`, PMI `{edge['pmi']}`"
            )
    else:
        lines.append("- No tag co-occurrence edges found.")
    lines.extend(["", "## Candidate Bundle Themes", ""])
    if themes["themes"]:
        for th in themes["themes"]:
            tags_str = ", ".join(f"`{t}`" for t in th["tags"])
            lines.append(f"- **{th['theme_id']}** ({th['plugin_count']} plugins): {tags_str}")
    else:
        lines.append("- No bundle themes met the clustering threshold.")
    return {
        "markdown": "\n".join(lines) + "\n",
        "theme_count": themes["summary"]["theme_count"],
        "orphan_count": orphans["summary"]["orphan_count"],
    }


_DISPATCH = {
    "build_tag_cooccurrence": _tool_build_tag_cooccurrence,
    "recommend_related_plugins": _tool_recommend_related_plugins,
    "detect_orphan_tags": _tool_detect_orphan_tags,
    "cluster_bundle_themes": _tool_cluster_bundle_themes,
    "render_tag_graph_report": _tool_render_tag_graph_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="registry-tag-graph")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
