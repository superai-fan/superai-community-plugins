"""Workload, expertise, and OOO-aware PR reviewer assignment engine (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-pr-review-assign"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assign_reviewers",
        "description": "Select reviewers for a PR balancing expertise, current load, OOO status, and capacity caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pr": {"type": "object"},
                "reviewers": {"type": "array", "items": {"type": "object"}},
                "required_count": {"type": "integer"},
                "include_shadow": {"type": "boolean"},
            },
            "required": ["pr", "reviewers"],
        },
    },
    {
        "name": "assign_pr_batch",
        "description": "Sequentially assign reviewers across a batch of PRs updating load dynamically.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "reviewers": {"type": "array", "items": {"type": "object"}},
                "required_count": {"type": "integer"},
            },
            "required": ["prs", "reviewers"],
        },
    },
    {
        "name": "check_reviewer_capacity",
        "description": "Summarize team reviewer availability, OOO count, and remaining review slots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reviewers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["reviewers"],
        },
    },
    {
        "name": "render_assignment_plan",
        "description": "Render a Markdown reviewer assignment report with resulting team load.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "reviewers": {"type": "array", "items": {"type": "object"}},
                "required_count": {"type": "integer"},
                "team_name": {"type": "string"},
            },
            "required": ["prs", "reviewers"],
        },
    },
]


def _normalize_reviewer(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each reviewer entry must be a JSON object.")
    name = str(raw.get("name", "")).strip()
    if not name:
        raise ValueError("Each reviewer entry requires a non-empty 'name'.")
    domains = [str(d).strip().lower() for d in (raw.get("domains") or raw.get("expertise") or []) if str(d).strip()]
    max_rev = max(1, int(raw.get("max_reviews", 5)))
    open_rev = max(0, int(raw.get("open_reviews", 0)))
    return {
        "name": name,
        "team": str(raw.get("team", "default")).strip() or "default",
        "domains": domains,
        "open_reviews": open_rev,
        "max_reviews": max_rev,
        "ooo": bool(raw.get("ooo", False)),
        "weight": max(0.2, float(raw.get("weight", 1.0))),
    }


def _normalize_pr(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each PR entry must be a JSON object.")
    pr_id = raw.get("id", raw.get("number", "unknown"))
    author = str(raw.get("author", "")).strip()
    paths = [str(p).strip().replace("\\", "/").lower() for p in (raw.get("paths") or raw.get("files") or []) if str(p).strip()]
    domains = [str(d).strip().lower() for d in (raw.get("domains") or []) if str(d).strip()]
    # Derive implicit domains from directory segments when not explicitly specified.
    if not domains and paths:
        inferred: set[str] = set()
        for path in paths:
            for seg in path.split("/")[:-1]:
                if seg not in {"src", "lib", "pkg", "packages", "apps", "tests"}:
                    inferred.add(seg)
        domains = sorted(inferred)
    return {
        "id": pr_id,
        "title": str(raw.get("title", f"PR #{pr_id}")).strip(),
        "author": author,
        "paths": paths,
        "domains": domains,
        "priority": str(raw.get("priority", "normal")).strip().lower(),
    }


def _expertise_score(pr: dict[str, Any], rev: dict[str, Any]) -> tuple[float, list[str]]:
    if not rev["domains"]:
        return 0.0, []
    matched: set[str] = set()
    for dom in rev["domains"]:
        if dom in pr["domains"] or any(dom in p for p in pr["paths"]):
            matched.add(dom)
    if not matched:
        return 0.0, []
    denom = max(1, len(pr["domains"]) or 1)
    ratio = min(1.0, len(matched) / denom)
    return round(55.0 * ratio, 1), sorted(matched)


def _score_candidate(pr: dict[str, Any], rev: dict[str, Any]) -> dict[str, Any]:
    exp_pts, matched_domains = _expertise_score(pr, rev)
    load_ratio = rev["open_reviews"] / rev["max_reviews"]
    capacity_pts = round(max(0.0, (1.0 - load_ratio) * 35.0), 1)
    weight_pts = round(min(10.0, rev["weight"] * 5.0), 1)
    total = round(exp_pts + capacity_pts + weight_pts, 1)
    at_capacity = rev["open_reviews"] >= rev["max_reviews"]
    return {
        "name": rev["name"],
        "team": rev["team"],
        "score": total,
        "expertise_points": exp_pts,
        "capacity_points": capacity_pts,
        "matched_domains": matched_domains,
        "open_reviews": rev["open_reviews"],
        "max_reviews": rev["max_reviews"],
        "at_capacity": at_capacity,
    }


def assign_reviewers(
    pr: dict[str, Any],
    reviewers: list[dict[str, Any]],
    required_count: int = 2,
    include_shadow: bool = False,
) -> dict[str, Any]:
    """Select optimal reviewers for a single PR with transparent rationale."""
    if not isinstance(reviewers, list):
        raise ValueError("'reviewers' must be a list of reviewer objects.")
    norm_pr = _normalize_pr(pr)
    pool = [_normalize_reviewer(r) for r in reviewers]
    need = max(1, int(required_count))

    excluded_author: list[str] = []
    excluded_ooo: list[str] = []
    candidates: list[dict[str, Any]] = []

    for rev in pool:
        if rev["name"] == norm_pr["author"]:
            excluded_author.append(rev["name"])
            continue
        if rev["ooo"]:
            excluded_ooo.append(rev["name"])
            continue
        candidates.append(_score_candidate(norm_pr, rev))

    # Prefer reviewers below capacity first, then highest composite score.
    candidates.sort(key=lambda c: (c["at_capacity"], -c["score"], c["open_reviews"], c["name"]))
    selected = candidates[:need]

    shadow: dict[str, Any] | None = None
    if include_shadow:
        selected_names = {s["name"] for s in selected}
        remaining = [c for c in candidates if c["name"] not in selected_names and not c["at_capacity"]]
        # Prefer someone outside primary matched domains to spread knowledge.
        remaining.sort(key=lambda c: (len(c["matched_domains"]) > 0, c["open_reviews"], -c["score"], c["name"]))
        if remaining:
            shadow = remaining[0]

    shortfall = max(0, need - len(selected))
    return {
        "pr_id": norm_pr["id"],
        "author": norm_pr["author"],
        "domains": norm_pr["domains"],
        "required_count": need,
        "assigned_count": len(selected),
        "shortfall": shortfall,
        "assigned": selected,
        "shadow_reviewer": shadow,
        "excluded_ooo": sorted(excluded_ooo),
        "excluded_author": excluded_author,
    }


def assign_pr_batch(
    prs: list[dict[str, Any]],
    reviewers: list[dict[str, Any]],
    required_count: int = 2,
) -> dict[str, Any]:
    """Assign reviewers sequentially across multiple PRs updating open_reviews live."""
    if not isinstance(prs, list) or not isinstance(reviewers, list):
        raise ValueError("'prs' and 'reviewers' must be lists.")
    live_pool = [_normalize_reviewer(r) for r in reviewers]
    by_name = {r["name"]: r for r in live_pool}
    assignments: list[dict[str, Any]] = []
    shortfalls = 0

    for raw_pr in prs:
        res = assign_reviewers(raw_pr, live_pool, required_count=required_count, include_shadow=False)
        for pick in res["assigned"]:
            by_name[pick["name"]]["open_reviews"] += 1
        shortfalls += res["shortfall"]
        assignments.append(res)

    final_load = [
        {
            "name": r["name"],
            "open_reviews": r["open_reviews"],
            "max_reviews": r["max_reviews"],
            "ooo": r["ooo"],
            "utilization_pct": round((r["open_reviews"] / r["max_reviews"]) * 100.0, 1),
        }
        for r in sorted(live_pool, key=lambda x: (-x["open_reviews"], x["name"]))
    ]
    return {
        "pr_count": len(assignments),
        "total_shortfall": shortfalls,
        "assignments": assignments,
        "final_load": final_load,
    }


def check_reviewer_capacity(reviewers: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize reviewer availability, OOO count, and free review slots."""
    if not isinstance(reviewers, list):
        raise ValueError("'reviewers' must be a list of reviewer objects.")
    pool = [_normalize_reviewer(r) for r in reviewers]
    ooo_names: list[str] = []
    saturated: list[str] = []
    available_slots = 0
    for rev in pool:
        if rev["ooo"]:
            ooo_names.append(rev["name"])
            continue
        free = max(0, rev["max_reviews"] - rev["open_reviews"])
        available_slots += free
        if free == 0:
            saturated.append(rev["name"])

    return {
        "reviewer_count": len(pool),
        "ooo_count": len(ooo_names),
        "saturated_count": len(saturated),
        "active_available_count": len(pool) - len(ooo_names) - len(saturated),
        "total_free_slots": available_slots,
        "ooo_reviewers": sorted(ooo_names),
        "saturated_reviewers": sorted(saturated),
    }


def render_assignment_plan(
    prs: list[dict[str, Any]],
    reviewers: list[dict[str, Any]],
    required_count: int = 2,
    team_name: str = "engineering",
) -> dict[str, Any]:
    """Render a Markdown reviewer assignment plan and final load table."""
    batch = assign_pr_batch(prs, reviewers, required_count=required_count)
    lines = [
        f"# PR Reviewer Assignment Plan: {team_name}",
        "",
        f"- PRs routed: **{batch['pr_count']}** | Shortfalls: **{batch['total_shortfall']}**",
        "",
        "## Assignments / 指派结果",
        "",
        "| PR | Author | Assigned | Domains |",
        "| --- | --- | --- | --- |",
    ]
    for item in batch["assignments"]:
        picks = ", ".join(f"{a['name']} ({a['score']})" for a in item["assigned"]) or "NONE"
        doms = ", ".join(item["domains"]) or "-"
        lines.append(f"| #{item['pr_id']} | {item['author'] or '-'} | {picks} | {doms} |")

    lines.extend(
        [
            "",
            "## Resulting Reviewer Load / 分配后负载",
            "",
            "| Reviewer | Open / Max | Utilization | OOO |",
            "| --- | --- | ---: | --- |",
        ]
    )
    for row in batch["final_load"]:
        lines.append(
            f"| {row['name']} | {row['open_reviews']} / {row['max_reviews']} | {row['utilization_pct']}% | {row['ooo']} |"
        )

    return {
        "team_name": team_name,
        "pr_count": batch["pr_count"],
        "total_shortfall": batch["total_shortfall"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-review-assign."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "assign_reviewers":
        return assign_reviewers(
            pr=args.get("pr", {}),
            reviewers=args.get("reviewers", []),
            required_count=int(args.get("required_count", 2)),
            include_shadow=bool(args.get("include_shadow", False)),
        )
    if name == "assign_pr_batch":
        return assign_pr_batch(
            prs=args.get("prs", []),
            reviewers=args.get("reviewers", []),
            required_count=int(args.get("required_count", 2)),
        )
    if name == "check_reviewer_capacity":
        return check_reviewer_capacity(reviewers=args.get("reviewers", []))
    if name == "render_assignment_plan":
        return render_assignment_plan(
            prs=args.get("prs", []),
            reviewers=args.get("reviewers", []),
            required_count=int(args.get("required_count", 2)),
            team_name=str(args.get("team_name", "engineering")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_review_assign", description="PR reviewer assignment CLI")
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
