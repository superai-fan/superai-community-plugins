"""Open PR aging, conflict, and stale backlog triage plugin (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-pr-stale-triage"

DEFAULT_POLICY: dict[str, Any] = {
    "stale_days": 14,
    "close_days": 30,
    "review_sla_days": 3,
    "aging_warn_days": 7,
    "large_pr_lines": 500,
    "exempt_labels": ["keep-open", "pinned", "long-running", "rfc"],
    "priority_multipliers": {
        "p0": 1.6,
        "blocker": 1.6,
        "critical": 1.5,
        "security": 1.5,
        "hotfix": 1.5,
        "p1": 1.3,
        "urgent": 1.3,
        "p2": 1.1,
        "p3": 0.9,
        "low-priority": 0.85,
    },
}

VALID_CI_STATES = {"passing", "failing", "pending", "unknown"}
VALID_REVIEW_STATES = {
    "approved",
    "changes_requested",
    "pending",
    "unassigned",
    "draft",
}

ACTION_ORDER = [
    "ready_to_merge",
    "ping_reviewer",
    "rebase_author",
    "fix_ci",
    "stale_warning",
    "close_candidate",
    "active",
]

ACTION_LABELS: dict[str, str] = {
    "ready_to_merge": "Ready to Merge / 可合并",
    "ping_reviewer": "Ping Reviewer / 催审提醒",
    "rebase_author": "Request Rebase / 请作者变基",
    "fix_ci": "Fix CI Failure / 修复流水线",
    "stale_warning": "Stale Warning / 过期预警",
    "close_candidate": "Close Candidate / 建议关闭",
    "active": "Active / 正常推进",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_pr_backlog",
        "description": "Compute risk, staleness, and priority-weighted triage scores for open PRs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "policy": {"type": "object"},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "route_pr_actions",
        "description": "Route open PRs into ping, rebase, fix-CI, merge, stale-warning, or close queues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "policy": {"type": "object"},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "summarize_reviewer_load",
        "description": "Summarize open PR load, average wait time, and SLA breaches per reviewer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "policy": {"type": "object"},
            },
            "required": ["prs"],
        },
    },
    {
        "name": "render_triage_board",
        "description": "Render a Markdown triage board with queue buckets, aging stats, and suggested nudges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prs": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "reference_date": {"type": "string"},
                "policy": {"type": "object"},
                "max_items_per_bucket": {"type": "integer"},
            },
            "required": ["prs"],
        },
    },
]


def _merge_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    merged = {
        "stale_days": int(DEFAULT_POLICY["stale_days"]),
        "close_days": int(DEFAULT_POLICY["close_days"]),
        "review_sla_days": int(DEFAULT_POLICY["review_sla_days"]),
        "aging_warn_days": int(DEFAULT_POLICY["aging_warn_days"]),
        "large_pr_lines": int(DEFAULT_POLICY["large_pr_lines"]),
        "exempt_labels": list(DEFAULT_POLICY["exempt_labels"]),
        "priority_multipliers": dict(DEFAULT_POLICY["priority_multipliers"]),
    }
    if not policy:
        return merged
    for key in ("stale_days", "close_days", "review_sla_days", "aging_warn_days", "large_pr_lines"):
        if key in policy:
            val = int(policy[key])
            if val < 0:
                raise ValueError(f"Policy field '{key}' must be non-negative.")
            merged[key] = val
    if merged["close_days"] < merged["stale_days"]:
        raise ValueError("Policy 'close_days' must be >= 'stale_days'.")
    if "exempt_labels" in policy:
        merged["exempt_labels"] = [str(x).strip().lower() for x in policy["exempt_labels"] if str(x).strip()]
    if "priority_multipliers" in policy and isinstance(policy["priority_multipliers"], dict):
        for label, mult in policy["priority_multipliers"].items():
            merged["priority_multipliers"][str(label).strip().lower()] = max(0.1, float(mult))
    return merged


def _parse_iso_date(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date string: {value}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _days_between(start_iso: str, ref_dt: datetime) -> float:
    start_dt = _parse_iso_date(start_iso)
    delta = (ref_dt - start_dt).total_seconds() / 86400.0
    return max(0.0, round(delta, 2))


def _normalize_pr(raw: dict[str, Any], ref_dt: datetime) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each PR entry must be a JSON object.")
    pr_id = raw.get("id")
    if pr_id is None:
        raise ValueError("Each PR entry requires an 'id' field.")
    title = str(raw.get("title", f"PR #{pr_id}")).strip() or f"PR #{pr_id}"
    author = str(raw.get("author", "unknown")).strip() or "unknown"

    if "created_days_ago" in raw:
        age_days = max(0.0, float(raw["created_days_ago"]))
    elif raw.get("created_at"):
        age_days = _days_between(str(raw["created_at"]), ref_dt)
    else:
        age_days = 0.0

    if "last_activity_days_ago" in raw:
        idle_days = max(0.0, float(raw["last_activity_days_ago"]))
    elif raw.get("updated_at"):
        idle_days = _days_between(str(raw["updated_at"]), ref_dt)
    else:
        idle_days = age_days

    if idle_days > age_days and "created_days_ago" in raw and "last_activity_days_ago" in raw:
        idle_days = age_days

    labels_raw = raw.get("labels") or []
    labels = [str(item).strip().lower() for item in labels_raw if str(item).strip()]

    reviewers_raw = raw.get("reviewers") or []
    reviewers = [str(item).strip() for item in reviewers_raw if str(item).strip()]

    ci_status = str(raw.get("ci_status", "unknown")).strip().lower()
    if ci_status not in VALID_CI_STATES:
        ci_status = "unknown"

    is_draft = bool(raw.get("draft", False))
    review_status = str(raw.get("review_status", "draft" if is_draft else ("pending" if reviewers else "unassigned"))).strip().lower()
    if review_status not in VALID_REVIEW_STATES:
        review_status = "pending" if reviewers else "unassigned"
    if is_draft:
        review_status = "draft"

    additions = max(0, int(raw.get("additions", 0)))
    deletions = max(0, int(raw.get("deletions", 0)))
    changed_lines = additions + deletions if ("additions" in raw or "deletions" in raw) else max(0, int(raw.get("changed_lines", 0)))

    return {
        "id": pr_id,
        "title": title,
        "author": author,
        "age_days": round(age_days, 2),
        "idle_days": round(idle_days, 2),
        "labels": labels,
        "reviewers": reviewers,
        "ci_status": ci_status,
        "review_status": review_status,
        "has_conflict": bool(raw.get("has_conflict", False)),
        "is_draft": is_draft,
        "changed_lines": changed_lines,
        "approvals": max(0, int(raw.get("approvals", 0))),
        "required_approvals": max(0, int(raw.get("required_approvals", 1))),
    }


def _priority_multiplier(labels: list[str], policy: dict[str, Any]) -> tuple[float, list[str]]:
    mult_map = policy["priority_multipliers"]
    matched = [lbl for lbl in labels if lbl in mult_map]
    if not matched:
        return 1.0, []
    highest = max(mult_map[lbl] for lbl in matched)
    return round(highest, 2), matched


def _score_single_pr(pr: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    factors: list[dict[str, Any]] = []
    base = 0.0

    age_pts = min(30.0, pr["age_days"] * 1.0)
    if age_pts > 0:
        factors.append({"factor": "aging", "points": round(age_pts, 1), "detail": f"{pr['age_days']}d open"})
        base += age_pts

    idle_pts = min(35.0, pr["idle_days"] * 1.8)
    if idle_pts > 0:
        factors.append({"factor": "idle_stall", "points": round(idle_pts, 1), "detail": f"{pr['idle_days']}d idle"})
        base += idle_pts

    if pr["has_conflict"]:
        factors.append({"factor": "merge_conflict", "points": 25.0, "detail": "has merge conflict"})
        base += 25.0

    if pr["ci_status"] == "failing":
        factors.append({"factor": "ci_failure", "points": 18.0, "detail": "CI failing"})
        base += 18.0
    elif pr["ci_status"] == "pending":
        factors.append({"factor": "ci_pending", "points": 6.0, "detail": "CI pending"})
        base += 6.0

    if pr["review_status"] == "unassigned" and not pr["is_draft"]:
        factors.append({"factor": "unassigned_review", "points": 14.0, "detail": "no reviewer assigned"})
        base += 14.0
    elif pr["review_status"] == "pending" and pr["idle_days"] >= policy["review_sla_days"]:
        sla_over = pr["idle_days"] - policy["review_sla_days"]
        sla_pts = min(16.0, 8.0 + sla_over * 1.0)
        factors.append({"factor": "review_sla_breach", "points": round(sla_pts, 1), "detail": f"over {policy['review_sla_days']}d SLA"})
        base += sla_pts

    if pr["changed_lines"] >= policy["large_pr_lines"]:
        factors.append({"factor": "large_diff", "points": 10.0, "detail": f"{pr['changed_lines']} lines"})
        base += 10.0

    if pr["is_draft"]:
        factors.append({"factor": "draft_dampener", "points": -15.0, "detail": "draft PR"})
        base = max(0.0, base - 15.0)

    exempt_hits = [lbl for lbl in pr["labels"] if lbl in policy["exempt_labels"]]
    mult, priority_labels = _priority_multiplier(pr["labels"], policy)
    final_score = round(min(100.0, base * mult), 1)

    if final_score >= 70.0:
        band = "critical"
    elif final_score >= 45.0:
        band = "high"
    elif final_score >= 25.0:
        band = "medium"
    else:
        band = "low"

    return {
        "id": pr["id"],
        "title": pr["title"],
        "author": pr["author"],
        "age_days": pr["age_days"],
        "idle_days": pr["idle_days"],
        "review_status": pr["review_status"],
        "ci_status": pr["ci_status"],
        "has_conflict": pr["has_conflict"],
        "is_draft": pr["is_draft"],
        "reviewers": pr["reviewers"],
        "labels": pr["labels"],
        "changed_lines": pr["changed_lines"],
        "approvals": pr["approvals"],
        "required_approvals": pr["required_approvals"],
        "priority_labels": priority_labels,
        "priority_multiplier": mult,
        "exempt": bool(exempt_hits),
        "exempt_labels": exempt_hits,
        "score": final_score,
        "risk_band": band,
        "factors": factors,
    }


def score_pr_backlog(
    prs: list[dict[str, Any]],
    reference_date: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score all open PRs and return ranked results plus summary statistics."""
    if not isinstance(prs, list):
        raise ValueError("'prs' must be a list of PR objects.")
    cfg = _merge_policy(policy)
    ref_dt = _parse_iso_date(reference_date)
    scored = [_score_single_pr(_normalize_pr(item, ref_dt), cfg) for item in prs]
    scored.sort(key=lambda item: (-item["score"], -item["idle_days"], str(item["id"])))

    total = len(scored)
    avg_score = round(sum(x["score"] for x in scored) / total, 1) if total else 0.0
    avg_age = round(sum(x["age_days"] for x in scored) / total, 1) if total else 0.0
    conflicts = sum(1 for x in scored if x["has_conflict"])
    band_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for item in scored:
        band_counts[item["risk_band"]] += 1

    return {
        "total_prs": total,
        "average_score": avg_score,
        "average_age_days": avg_age,
        "conflict_count": conflicts,
        "risk_bands": band_counts,
        "policy": cfg,
        "items": scored,
    }


def _decide_action(item: dict[str, Any], cfg: dict[str, Any]) -> tuple[str, str, str]:
    approvals_met = item["approvals"] >= item["required_approvals"] and item["required_approvals"] > 0
    if (
        not item["is_draft"]
        and (item["review_status"] == "approved" or approvals_met)
        and item["ci_status"] == "passing"
        and not item["has_conflict"]
    ):
        return "ready_to_merge", "owner", "Approved with passing CI and no conflicts; ready to merge."

    if item["has_conflict"]:
        return "rebase_author", item["author"], "Merge conflict detected; ask author to rebase onto base branch."

    if not item["exempt"] and item["idle_days"] >= cfg["close_days"]:
        return (
            "close_candidate",
            item["author"],
            f"Inactive for {item['idle_days']}d (>= {cfg['close_days']}d close threshold); propose closing.",
        )

    if item["ci_status"] == "failing":
        return "fix_ci", item["author"], "CI checks are failing; author should resolve before re-review."

    if not item["is_draft"] and item["review_status"] in {"pending", "unassigned"} and item["idle_days"] >= cfg["review_sla_days"]:
        target = ", ".join(item["reviewers"]) if item["reviewers"] else "triage-lead"
        reason = (
            f"Unassigned reviewer for {item['idle_days']}d; route to {target}."
            if not item["reviewers"]
            else f"Review idle for {item['idle_days']}d (>= {cfg['review_sla_days']}d SLA); ping {target}."
        )
        return "ping_reviewer", target, reason

    if not item["exempt"] and item["idle_days"] >= cfg["stale_days"]:
        return (
            "stale_warning",
            item["author"],
            f"Idle for {item['idle_days']}d (>= {cfg['stale_days']}d stale threshold); post reminder.",
        )

    return "active", item["author"], "Within active lifecycle thresholds."


def route_pr_actions(
    prs: list[dict[str, Any]],
    reference_date: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify each open PR into an actionable triage queue."""
    scored_result = score_pr_backlog(prs, reference_date=reference_date, policy=policy)
    cfg = scored_result["policy"]
    buckets: dict[str, list[dict[str, Any]]] = {action: [] for action in ACTION_ORDER}
    routed_items: list[dict[str, Any]] = []

    for item in scored_result["items"]:
        action, target, reason = _decide_action(item, cfg)
        entry = {
            **item,
            "action": action,
            "action_target": target,
            "action_reason": reason,
        }
        buckets[action].append(entry)
        routed_items.append(entry)

    counts = {action: len(buckets[action]) for action in ACTION_ORDER}
    return {
        "total_prs": scored_result["total_prs"],
        "average_score": scored_result["average_score"],
        "average_age_days": scored_result["average_age_days"],
        "conflict_count": scored_result["conflict_count"],
        "counts_by_action": counts,
        "queues": buckets,
        "items": routed_items,
    }


def summarize_reviewer_load(
    prs: list[dict[str, Any]],
    reference_date: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate open PR review backlog and SLA breaches per reviewer."""
    routed = route_pr_actions(prs, reference_date=reference_date, policy=policy)
    cfg = _merge_policy(policy)
    stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"pending_count": 0, "total_assigned": 0, "overdue_count": 0, "wait_days": [], "pr_ids": []}
    )
    unassigned_ids: list[Any] = []

    for item in routed["items"]:
        if item["is_draft"]:
            continue
        if not item["reviewers"]:
            unassigned_ids.append(item["id"])
            continue
        is_pending = item["review_status"] == "pending"
        is_overdue = is_pending and item["idle_days"] >= cfg["review_sla_days"]
        for reviewer in item["reviewers"]:
            rec = stats[reviewer]
            rec["total_assigned"] += 1
            rec["pr_ids"].append(item["id"])
            if is_pending:
                rec["pending_count"] += 1
                rec["wait_days"].append(item["idle_days"])
            if is_overdue:
                rec["overdue_count"] += 1

    reviewers_out: list[dict[str, Any]] = []
    for reviewer, rec in stats.items():
        avg_wait = round(sum(rec["wait_days"]) / len(rec["wait_days"]), 1) if rec["wait_days"] else 0.0
        max_wait = round(max(rec["wait_days"]), 1) if rec["wait_days"] else 0.0
        reviewers_out.append(
            {
                "reviewer": reviewer,
                "total_assigned": rec["total_assigned"],
                "pending_count": rec["pending_count"],
                "overdue_count": rec["overdue_count"],
                "avg_wait_days": avg_wait,
                "max_wait_days": max_wait,
                "pr_ids": rec["pr_ids"],
            }
        )
    reviewers_out.sort(key=lambda r: (-r["overdue_count"], -r["pending_count"], -r["avg_wait_days"], r["reviewer"]))

    return {
        "reviewer_count": len(reviewers_out),
        "unassigned_count": len(unassigned_ids),
        "unassigned_pr_ids": unassigned_ids,
        "reviewers": reviewers_out,
    }


def render_triage_board(
    prs: list[dict[str, Any]],
    title: str = "Open PR Triage Board",
    reference_date: str | None = None,
    policy: dict[str, Any] | None = None,
    max_items_per_bucket: int = 10,
) -> dict[str, Any]:
    """Render a Markdown PR triage board covering action queues and reviewer load."""
    routed = route_pr_actions(prs, reference_date=reference_date, policy=policy)
    load = summarize_reviewer_load(prs, reference_date=reference_date, policy=policy)
    limit = max(1, int(max_items_per_bucket))

    lines = [
        f"# {title}",
        "",
        f"- Total open PRs: **{routed['total_prs']}**",
        f"- Average risk score: **{routed['average_score']}**",
        f"- Average age: **{routed['average_age_days']}d**",
        f"- Merge conflicts: **{routed['conflict_count']}**",
        f"- Unassigned PRs: **{load['unassigned_count']}**",
        "",
    ]

    for action in ACTION_ORDER:
        queue = routed["queues"][action]
        if not queue:
            continue
        lines.append(f"## {ACTION_LABELS[action]} ({len(queue)})")
        lines.append("")
        lines.append("| PR | Title | Score | Age/Idle | Target | Reason |")
        lines.append("| --- | --- | ---: | --- | --- | --- |")
        for entry in queue[:limit]:
            safe_title = entry["title"].replace("|", "/")
            lines.append(
                f"| #{entry['id']} | {safe_title} | {entry['score']} | {entry['age_days']}d / {entry['idle_days']}d | {entry['action_target']} | {entry['action_reason']} |"
            )
        if len(queue) > limit:
            lines.append(f"| ... | ({len(queue) - limit} more PRs omitted) | | | | |")
        lines.append("")

    if load["reviewers"]:
        lines.append("## Reviewer Load / 评审负载")
        lines.append("")
        lines.append("| Reviewer | Pending | Overdue | Avg Wait | Max Wait |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        for rev in load["reviewers"]:
            lines.append(
                f"| {rev['reviewer']} | {rev['pending_count']} | {rev['overdue_count']} | {rev['avg_wait_days']}d | {rev['max_wait_days']}d |"
            )
        lines.append("")

    return {
        "title": title,
        "total_prs": routed["total_prs"],
        "counts_by_action": routed["counts_by_action"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-stale-triage."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "score_pr_backlog":
        return score_pr_backlog(
            prs=args.get("prs", []),
            reference_date=args.get("reference_date"),
            policy=args.get("policy"),
        )
    if name == "route_pr_actions":
        return route_pr_actions(
            prs=args.get("prs", []),
            reference_date=args.get("reference_date"),
            policy=args.get("policy"),
        )
    if name == "summarize_reviewer_load":
        return summarize_reviewer_load(
            prs=args.get("prs", []),
            reference_date=args.get("reference_date"),
            policy=args.get("policy"),
        )
    if name == "render_triage_board":
        return render_triage_board(
            prs=args.get("prs", []),
            title=str(args.get("title", "Open PR Triage Board")),
            reference_date=args.get("reference_date"),
            policy=args.get("policy"),
            max_items_per_bucket=int(args.get("max_items_per_bucket", 10)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_stale_triage", description="Open PR aging and stale triage CLI")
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
