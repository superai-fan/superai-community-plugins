"""Contributor bus factor, timezone overlap, and review-pair graph analyzer (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-git-author-stats"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_bus_factor",
        "description": "Compute per-module contributor concentration and bus-factor risk from commit history.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "threshold_pct": {"type": "number"},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "analyze_timezone_overlap",
        "description": "Compute UTC working-hour overlap windows across contributors using tz_offset hours.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "contributors": {"type": "array", "items": {"type": "object"}},
                "work_start_hour": {"type": "integer"},
                "work_end_hour": {"type": "integer"},
            },
            "required": ["contributors"],
        },
    },
    {
        "name": "build_review_pair_graph",
        "description": "Build author-reviewer interaction edges and detect strong silos or isolated reviewers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reviews": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["reviews"],
        },
    },
    {
        "name": "render_collab_report",
        "description": "Render a Markdown collaboration report combining bus factor, timezones, and review pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "reviews": {"type": "array", "items": {"type": "object"}},
                "contributors": {"type": "array", "items": {"type": "object"}},
                "repo_name": {"type": "string"},
            },
            "required": ["commits"],
        },
    },
]


def _count_for_threshold(sorted_counts: list[int], threshold_frac: float) -> int:
    total = sum(sorted_counts)
    if total == 0:
        return 0
    acc = 0
    for idx, cnt in enumerate(sorted_counts, 1):
        acc += cnt
        if acc / total >= threshold_frac:
            return idx
    return len(sorted_counts)


def compute_bus_factor(
    commits: list[dict[str, Any]],
    threshold_pct: float = 50.0,
) -> dict[str, Any]:
    """Compute bus factor and top-author concentration per module."""
    if not isinstance(commits, list):
        raise ValueError("'commits' must be a list of commit objects.")
    frac = max(0.1, min(1.0, float(threshold_pct) / 100.0))
    mod_authors: dict[str, Counter[str]] = defaultdict(Counter)
    overall_authors: Counter[str] = Counter()

    for raw in commits:
        if not isinstance(raw, dict):
            raise ValueError("Each commit entry must be a JSON object.")
        author = str(raw.get("author", "")).strip()
        if not author:
            raise ValueError("Each commit entry requires a non-empty 'author'.")
        module = str(raw.get("module", "root")).strip() or "root"
        weight = max(1, int(raw.get("weight", 1)))
        mod_authors[module][author] += weight
        overall_authors[author] += weight

    modules_out: list[dict[str, Any]] = []
    for mod in sorted(mod_authors):
        counter = mod_authors[mod]
        ordered = counter.most_common()
        total = sum(c for _, c in ordered)
        bf = _count_for_threshold([c for _, c in ordered], frac)
        top_author, top_cnt = ordered[0]
        top_share = round((top_cnt / total) * 100.0, 1) if total else 0.0
        risk = "critical" if bf == 1 and top_share >= 70.0 else ("high" if bf == 1 else ("medium" if bf == 2 else "low"))
        modules_out.append(
            {
                "module": mod,
                "commit_count": total,
                "author_count": len(ordered),
                "bus_factor": bf,
                "top_author": top_author,
                "top_author_share_pct": top_share,
                "risk": risk,
            }
        )

    modules_out.sort(key=lambda m: (m["bus_factor"], -m["top_author_share_pct"], m["module"]))
    overall_ordered = overall_authors.most_common()
    overall_bf = _count_for_threshold([c for _, c in overall_ordered], frac)
    return {
        "module_count": len(modules_out),
        "author_count": len(overall_ordered),
        "overall_bus_factor": overall_bf,
        "at_risk_module_count": sum(1 for m in modules_out if m["bus_factor"] == 1),
        "modules": modules_out,
    }


def _utc_hours_set(tz_offset: float, start_h: int, end_h: int) -> set[int]:
    hours: set[int] = set()
    shift = int(round(tz_offset))
    for local_h in range(start_h, end_h):
        hours.add((local_h - shift) % 24)
    return hours


def analyze_timezone_overlap(
    contributors: list[dict[str, Any]],
    work_start_hour: int = 9,
    work_end_hour: int = 18,
) -> dict[str, Any]:
    """Compute pairwise and team-wide UTC working-hour overlap windows."""
    if not isinstance(contributors, list):
        raise ValueError("'contributors' must be a list of contributor objects.")
    start_h = max(0, min(23, int(work_start_hour)))
    end_h = max(start_h + 1, min(24, int(work_end_hour)))

    parsed: list[dict[str, Any]] = []
    for raw in contributors:
        if not isinstance(raw, dict):
            raise ValueError("Each contributor entry must be a JSON object.")
        name = str(raw.get("name", raw.get("author", ""))).strip()
        if not name:
            raise ValueError("Each contributor requires a non-empty 'name'.")
        tz = float(raw.get("tz_offset", 0.0))
        if tz < -12 or tz > 14:
            raise ValueError(f"Invalid UTC offset {tz} for '{name}'; must be in [-12, 14].")
        parsed.append({"name": name, "tz_offset": tz, "utc_hours": _utc_hours_set(tz, start_h, end_h)})

    if not parsed:
        return {"contributor_count": 0, "all_overlap_hours": [], "best_utc_hours": [], "pairs": []}

    common = set.intersection(*(p["utc_hours"] for p in parsed))
    hour_counts: Counter[int] = Counter()
    for p in parsed:
        for h in p["utc_hours"]:
            hour_counts[h] += 1
    max_cov = max(hour_counts.values())
    best_hours = sorted(h for h, cnt in hour_counts.items() if cnt == max_cov)

    pairs: list[dict[str, Any]] = []
    for i in range(len(parsed)):
        for j in range(i + 1, len(parsed)):
            shared = sorted(parsed[i]["utc_hours"] & parsed[j]["utc_hours"])
            pairs.append(
                {
                    "pair": [parsed[i]["name"], parsed[j]["name"]],
                    "overlap_hours": len(shared),
                    "shared_utc_hours": shared,
                    "sync_friendly": len(shared) >= 3,
                }
            )
    pairs.sort(key=lambda p: (p["overlap_hours"], p["pair"][0]))

    return {
        "contributor_count": len(parsed),
        "all_overlap_hour_count": len(common),
        "all_overlap_hours": sorted(common),
        "best_utc_hours": best_hours,
        "best_utc_coverage": max_cov,
        "pairs": pairs,
    }


def build_review_pair_graph(reviews: list[dict[str, Any]]) -> dict[str, Any]:
    """Build author->reviewer directed interaction edges and detect review silos."""
    if not isinstance(reviews, list):
        raise ValueError("'reviews' must be a list of review objects.")
    edge_counts: Counter[tuple[str, str]] = Counter()
    undirected: Counter[tuple[str, str]] = Counter()
    nodes: set[str] = set()
    author_totals: Counter[str] = Counter()

    for raw in reviews:
        if not isinstance(raw, dict):
            raise ValueError("Each review entry must be a JSON object.")
        author = str(raw.get("author", "")).strip()
        reviewer = str(raw.get("reviewer", "")).strip()
        if not author or not reviewer or author == reviewer:
            continue
        nodes.add(author)
        nodes.add(reviewer)
        edge_counts[(author, reviewer)] += 1
        author_totals[author] += 1
        pair_key = (min(author, reviewer), max(author, reviewer))
        undirected[pair_key] += 1

    edges = [
        {
            "author": auth,
            "reviewer": rev,
            "count": cnt,
            "share_of_author_pct": round((cnt / author_totals[auth]) * 100.0, 1),
        }
        for (auth, rev), cnt in edge_counts.most_common()
    ]
    silo_edges = [e for e in edges if e["count"] >= 3 and e["share_of_author_pct"] >= 70.0]
    reciprocal_pairs = [
        {"pair": list(pair), "total_reviews": cnt}
        for pair, cnt in undirected.most_common()
        if edge_counts[(pair[0], pair[1])] > 0 and edge_counts[(pair[1], pair[0])] > 0
    ]

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "silo_count": len(silo_edges),
        "reciprocal_pair_count": len(reciprocal_pairs),
        "edges": edges,
        "silo_alerts": silo_edges,
        "reciprocal_pairs": reciprocal_pairs,
    }


def render_collab_report(
    commits: list[dict[str, Any]],
    reviews: list[dict[str, Any]] | None = None,
    contributors: list[dict[str, Any]] | None = None,
    repo_name: str = "repository",
) -> dict[str, Any]:
    """Render a Markdown contributor collaboration, timezone, and bus-factor report."""
    bf = compute_bus_factor(commits)
    lines = [
        f"# Contributor Collaboration Report: {repo_name}",
        "",
        f"- Overall bus factor: **{bf['overall_bus_factor']}** across **{bf['author_count']}** author(s)",
        f"- At-risk modules (BF=1): **{bf['at_risk_module_count']} / {bf['module_count']}**",
        "",
        "## Module Bus Factor / 模块巴士因子",
        "",
        "| Module | Commits | Authors | BF | Top Author | Share | Risk |",
        "| --- | ---: | ---: | ---: | --- | ---: | --- |",
    ]
    for mod in bf["modules"]:
        lines.append(
            f"| `{mod['module']}` | {mod['commit_count']} | {mod['author_count']} | {mod['bus_factor']} | {mod['top_author']} | {mod['top_author_share_pct']}% | {mod['risk']} |"
        )

    if contributors:
        tz = analyze_timezone_overlap(contributors)
        lines.extend(
            [
                "",
                "## Timezone Overlap / 时区重叠窗口",
                "",
                f"- Team-wide overlap hours (UTC): **{tz['all_overlap_hours']}** ({tz['all_overlap_hour_count']}h)",
                f"- Peak coverage UTC hours: **{tz['best_utc_hours']}** ({tz['best_utc_coverage']}/{tz['contributor_count']})",
            ]
        )

    if reviews:
        graph = build_review_pair_graph(reviews)
        lines.extend(
            [
                "",
                "## Review Pair Graph / 评审配对统计",
                "",
                f"- Collaboration edges: **{graph['edge_count']}** | Silo alerts: **{graph['silo_count']}** | Reciprocal pairs: **{graph['reciprocal_pair_count']}**",
            ]
        )

    return {
        "repo_name": repo_name,
        "overall_bus_factor": bf["overall_bus_factor"],
        "at_risk_module_count": bf["at_risk_module_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-author-stats."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_bus_factor":
        return compute_bus_factor(
            commits=args.get("commits", []),
            threshold_pct=float(args.get("threshold_pct", 50.0)),
        )
    if name == "analyze_timezone_overlap":
        return analyze_timezone_overlap(
            contributors=args.get("contributors", []),
            work_start_hour=int(args.get("work_start_hour", 9)),
            work_end_hour=int(args.get("work_end_hour", 18)),
        )
    if name == "build_review_pair_graph":
        return build_review_pair_graph(reviews=args.get("reviews", []))
    if name == "render_collab_report":
        return render_collab_report(
            commits=args.get("commits", []),
            reviews=args.get("reviews"),
            contributors=args.get("contributors"),
            repo_name=str(args.get("repo_name", "repository")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_author_stats", description="Contributor bus factor & collab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
