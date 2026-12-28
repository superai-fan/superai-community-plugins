"""Stale, merged, and orphan Git branch cleanup auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-git-branch-clean"

DEFAULT_POLICY: dict[str, Any] = {
    "default_branch": "main",
    "protected_patterns": ["main", "master", "develop", "release/*", "hotfix/*", "support/*"],
    "merged_grace_days": 7,
    "stale_days": 45,
    "orphan_days": 90,
    "keep_tag_prefixes": ["archive/", "backup/"],
}

CATEGORY_ORDER = [
    "delete_merged",
    "archive_stale",
    "review_orphan",
    "hold_open_pr",
    "keep_active",
    "protected",
]

CATEGORY_LABELS: dict[str, str] = {
    "delete_merged": "Safe Delete (Merged) / 可安全删除（已合入）",
    "archive_stale": "Archive & Prune (Stale) / 建议归档清理（陈旧）",
    "review_orphan": "Manual Review (Orphan) / 需人工复核（孤立）",
    "hold_open_pr": "Hold (Open PR) / 保留（有开放 PR）",
    "keep_active": "Keep Active / 活跃保留",
    "protected": "Protected / 受保护分支",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_branches",
        "description": "Classify branches into protected, delete_merged, archive_stale, review_orphan, hold_open_pr, or keep_active.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "policy": {"type": "object"},
            },
            "required": ["branches"],
        },
    },
    {
        "name": "build_pruning_plan",
        "description": "Create a phased, safety-gated branch pruning plan for merged, stale, and orphan branches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "policy": {"type": "object"},
                "batch_size": {"type": "integer"},
            },
            "required": ["branches"],
        },
    },
    {
        "name": "summarize_branch_owners",
        "description": "Aggregate stale, merged, and orphan branch debt per branch author.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "policy": {"type": "object"},
            },
            "required": ["branches"],
        },
    },
    {
        "name": "render_cleanup_report",
        "description": "Render a Markdown branch hygiene report with phased pruning plan and advisory Git commands.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array", "items": {"type": "object"}},
                "repo_name": {"type": "string"},
                "reference_date": {"type": "string"},
                "policy": {"type": "object"},
            },
            "required": ["branches"],
        },
    },
]


def _merge_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    cfg = {
        "default_branch": str(DEFAULT_POLICY["default_branch"]),
        "protected_patterns": list(DEFAULT_POLICY["protected_patterns"]),
        "merged_grace_days": int(DEFAULT_POLICY["merged_grace_days"]),
        "stale_days": int(DEFAULT_POLICY["stale_days"]),
        "orphan_days": int(DEFAULT_POLICY["orphan_days"]),
        "keep_tag_prefixes": list(DEFAULT_POLICY["keep_tag_prefixes"]),
    }
    if not policy:
        return cfg
    for key in ("merged_grace_days", "stale_days", "orphan_days"):
        if key in policy:
            val = int(policy[key])
            if val < 0:
                raise ValueError(f"Policy field '{key}' must be non-negative.")
            cfg[key] = val
    if cfg["orphan_days"] < cfg["stale_days"]:
        raise ValueError("Policy 'orphan_days' must be >= 'stale_days'.")
    if "default_branch" in policy and str(policy["default_branch"]).strip():
        cfg["default_branch"] = str(policy["default_branch"]).strip()
    if "protected_patterns" in policy:
        cfg["protected_patterns"] = [str(p).strip() for p in policy["protected_patterns"] if str(p).strip()]
    if "keep_tag_prefixes" in policy:
        cfg["keep_tag_prefixes"] = [str(p).strip() for p in policy["keep_tag_prefixes"] if str(p).strip()]
    return cfg


def _parse_iso(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO timestamp: {value}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _normalize_branch(raw: dict[str, Any], ref_dt: datetime) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each branch entry must be a JSON object.")
    name = str(raw.get("name", "")).strip()
    if not name:
        raise ValueError("Each branch entry requires a non-empty 'name'.")
    if "days_since_commit" in raw:
        age_days = max(0.0, float(raw["days_since_commit"]))
    elif raw.get("last_commit_at"):
        age_days = max(0.0, (ref_dt - _parse_iso(str(raw["last_commit_at"]))).total_seconds() / 86400.0)
    else:
        age_days = 0.0
    author = str(raw.get("author", "unknown")).strip() or "unknown"
    ahead = max(0, int(raw.get("ahead", 0)))
    behind = max(0, int(raw.get("behind", 0)))
    return {
        "name": name,
        "author": author,
        "age_days": round(age_days, 1),
        "merged": bool(raw.get("merged", False)),
        "has_open_pr": bool(raw.get("has_open_pr", False)),
        "ahead": ahead,
        "behind": behind,
        "is_protected_flag": bool(raw.get("protected", False)),
        "has_upstream": bool(raw.get("has_upstream", True)),
        "last_sha": str(raw.get("last_sha", ""))[:12],
    }


def _matches_any_pattern(name: str, patterns: list[str]) -> str | None:
    for pat in patterns:
        if fnmatch.fnmatchcase(name, pat):
            return pat
    return None


def _classify_one(branch: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    name = branch["name"]
    matched_pat = _matches_any_pattern(name, cfg["protected_patterns"])
    is_default = name == cfg["default_branch"]

    if is_default or branch["is_protected_flag"] or matched_pat:
        reason = "default branch" if is_default else (f"matched protected pattern '{matched_pat}'" if matched_pat else "marked protected")
        return {**branch, "status": "protected", "risk": "none", "reason": reason, "suggested_action": "keep"}

    if any(name.startswith(pref) for pref in cfg["keep_tag_prefixes"]):
        return {
            **branch,
            "status": "protected",
            "risk": "none",
            "reason": "matches retention prefix",
            "suggested_action": "keep",
        }

    if branch["has_open_pr"]:
        return {
            **branch,
            "status": "hold_open_pr",
            "risk": "low",
            "reason": "linked to an open PR",
            "suggested_action": "wait_pr_close",
        }

    if branch["merged"] and branch["age_days"] >= cfg["merged_grace_days"]:
        return {
            **branch,
            "status": "delete_merged",
            "risk": "low",
            "reason": f"merged and inactive for {branch['age_days']}d (>= {cfg['merged_grace_days']}d grace)",
            "suggested_action": "delete",
        }

    if not branch["merged"] and branch["ahead"] > 0 and branch["age_days"] >= cfg["orphan_days"]:
        return {
            **branch,
            "status": "review_orphan",
            "risk": "high",
            "reason": f"unmerged with {branch['ahead']} ahead commit(s), idle {branch['age_days']}d (>= {cfg['orphan_days']}d)",
            "suggested_action": "tag_and_review",
        }

    if not branch["merged"] and branch["age_days"] >= cfg["stale_days"]:
        risk = "medium" if branch["ahead"] > 0 else "low"
        return {
            **branch,
            "status": "archive_stale",
            "risk": risk,
            "reason": f"stale for {branch['age_days']}d (>= {cfg['stale_days']}d); ahead={branch['ahead']}",
            "suggested_action": "archive_or_delete",
        }

    if branch["merged"]:
        return {
            **branch,
            "status": "keep_active",
            "risk": "none",
            "reason": f"recently merged ({branch['age_days']}d < {cfg['merged_grace_days']}d grace)",
            "suggested_action": "wait_grace",
        }

    return {
        **branch,
        "status": "keep_active",
        "risk": "none",
        "reason": f"active within {cfg['stale_days']}d threshold",
        "suggested_action": "keep",
    }


def classify_branches(
    branches: list[dict[str, Any]],
    reference_date: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify all branches and return grouped buckets and hygiene summary metrics."""
    if not isinstance(branches, list):
        raise ValueError("'branches' must be a list of branch objects.")
    cfg = _merge_policy(policy)
    ref_dt = _parse_iso(reference_date)
    classified = [_classify_one(_normalize_branch(raw, ref_dt), cfg) for raw in branches]
    classified.sort(key=lambda b: (-b["age_days"], b["name"]))

    buckets: dict[str, list[dict[str, Any]]] = {cat: [] for cat in CATEGORY_ORDER}
    for item in classified:
        buckets[item["status"]].append(item)
    counts = {cat: len(buckets[cat]) for cat in CATEGORY_ORDER}
    cleanup_candidates = counts["delete_merged"] + counts["archive_stale"] + counts["review_orphan"]
    total = len(classified)
    hygiene_pct = round(((total - cleanup_candidates) / total) * 100.0, 1) if total else 100.0

    return {
        "total_branches": total,
        "cleanup_candidate_count": cleanup_candidates,
        "hygiene_score_pct": hygiene_pct,
        "counts_by_status": counts,
        "policy": cfg,
        "buckets": buckets,
        "items": classified,
    }


def build_pruning_plan(
    branches: list[dict[str, Any]],
    reference_date: str | None = None,
    policy: dict[str, Any] | None = None,
    batch_size: int = 20,
) -> dict[str, Any]:
    """Build a three-phase branch cleanup plan with safety gates."""
    size = max(1, int(batch_size))
    classified = classify_branches(branches, reference_date=reference_date, policy=policy)
    buckets = classified["buckets"]

    phase_defs = [
        ("phase_1_merged", "Phase 1: Merged branches past grace window", buckets["delete_merged"], "delete", "low"),
        ("phase_2_stale", "Phase 2: Stale unmerged branches (archive tag recommended)", buckets["archive_stale"], "tag_then_delete", "medium"),
        ("phase_3_orphan", "Phase 3: Orphan branches with ahead commits (owner sign-off required)", buckets["review_orphan"], "notify_owner_then_archive", "high"),
    ]

    phases: list[dict[str, Any]] = []
    for phase_id, label, items, action, risk in phase_defs:
        batches = [items[i : i + size] for i in range(0, len(items), size)]
        phases.append(
            {
                "phase_id": phase_id,
                "label": label,
                "action": action,
                "risk": risk,
                "branch_count": len(items),
                "batch_count": len(batches),
                "batches": [[b["name"] for b in batch] for batch in batches],
            }
        )

    return {
        "total_branches": classified["total_branches"],
        "cleanup_candidate_count": classified["cleanup_candidate_count"],
        "hygiene_score_pct": classified["hygiene_score_pct"],
        "protected_count": classified["counts_by_status"]["protected"],
        "hold_open_pr_count": classified["counts_by_status"]["hold_open_pr"],
        "phases": phases,
    }


def summarize_branch_owners(
    branches: list[dict[str, Any]],
    reference_date: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Summarize cleanup debt per branch author."""
    classified = classify_branches(branches, reference_date=reference_date, policy=policy)
    by_author: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "delete_merged": 0, "archive_stale": 0, "review_orphan": 0, "branches": []}
    )
    for item in classified["items"]:
        if item["status"] == "protected":
            continue
        rec = by_author[item["author"]]
        rec["total"] += 1
        rec["branches"].append(item["name"])
        if item["status"] in ("delete_merged", "archive_stale", "review_orphan"):
            rec[item["status"]] += 1

    owners = []
    for author, rec in by_author.items():
        debt = rec["delete_merged"] + rec["archive_stale"] + rec["review_orphan"]
        owners.append({"author": author, "debt_count": debt, **rec})
    owners.sort(key=lambda o: (-o["debt_count"], -o["review_orphan"], o["author"]))
    return {"owner_count": len(owners), "owners": owners}


def render_cleanup_report(
    branches: list[dict[str, Any]],
    repo_name: str = "repository",
    reference_date: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a Markdown cleanup audit report with advisory non-destructive commands."""
    classified = classify_branches(branches, reference_date=reference_date, policy=policy)
    plan = build_pruning_plan(branches, reference_date=reference_date, policy=policy)
    owners = summarize_branch_owners(branches, reference_date=reference_date, policy=policy)

    lines = [
        f"# Branch Cleanup Report: {repo_name}",
        "",
        f"- Total branches: **{classified['total_branches']}**",
        f"- Cleanup candidates: **{classified['cleanup_candidate_count']}**",
        f"- Branch hygiene score: **{classified['hygiene_score_pct']}%**",
        f"- Protected branches: **{classified['counts_by_status']['protected']}**",
        f"- Held for open PRs: **{classified['counts_by_status']['hold_open_pr']}**",
        "",
        "## Phased Plan / 分阶段清理计划",
        "",
    ]
    for phase in plan["phases"]:
        lines.append(f"### {phase['label']} ({phase['branch_count']})")
        if not phase["batches"]:
            lines.append("- None.")
            lines.append("")
            continue
        for idx, batch in enumerate(phase["batches"], 1):
            lines.append(f"- Batch {idx}: " + ", ".join(f"`{name}`" for name in batch))
        lines.append("")

    if owners["owners"]:
        lines.append("## Owner Debt / 作者分支积压")
        lines.append("")
        lines.append("| Author | Debt | Merged | Stale | Orphan |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        for own in owners["owners"][:10]:
            if own["debt_count"] == 0:
                continue
            lines.append(
                f"| {own['author']} | {own['debt_count']} | {own['delete_merged']} | {own['archive_stale']} | {own['review_orphan']} |"
            )
        lines.append("")

    merged_names = [b["name"] for b in classified["buckets"]["delete_merged"]]
    if merged_names:
        lines.append("## Advisory Commands / 参考清理命令")
        lines.append("")
        lines.append("```sh")
        for bname in merged_names[:15]:
            lines.append(f"git branch -d {bname}")
        lines.append("```")

    return {
        "repo_name": repo_name,
        "hygiene_score_pct": classified["hygiene_score_pct"],
        "cleanup_candidate_count": classified["cleanup_candidate_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-branch-clean."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "classify_branches":
        return classify_branches(
            branches=args.get("branches", []),
            reference_date=args.get("reference_date"),
            policy=args.get("policy"),
        )
    if name == "build_pruning_plan":
        return build_pruning_plan(
            branches=args.get("branches", []),
            reference_date=args.get("reference_date"),
            policy=args.get("policy"),
            batch_size=int(args.get("batch_size", 20)),
        )
    if name == "summarize_branch_owners":
        return summarize_branch_owners(
            branches=args.get("branches", []),
            reference_date=args.get("reference_date"),
            policy=args.get("policy"),
        )
    if name == "render_cleanup_report":
        return render_cleanup_report(
            branches=args.get("branches", []),
            repo_name=str(args.get("repo_name", "repository")),
            reference_date=args.get("reference_date"),
            policy=args.get("policy"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_branch_clean", description="Git branch cleanup auditor CLI")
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
