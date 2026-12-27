"""Release Train & Branch Merge Topology Planner (branch-merge-sim).

Pure Python 3.12 stdlib implementation providing:
- Branch staleness, behind-commit drift, and file-overlap risk analysis
- Dependency- and conflict-aware release train merge sequence simulator
- Cherry-pick / backport lag estimator against target release branches
- Markdown release train plan and Mermaid topology renderer
"""

from __future__ import annotations

import argparse
import json
from typing import Any

PLUGIN_ID = "superai-branch-merge-sim"


def _norm_path(path: str) -> str:
    return str(path).replace("\\", "/").strip().lstrip("/")


def _normalize_branches(branches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(branches, list) or not branches:
        raise ValueError("'branches' must be a non-empty list of branch objects.")
    seen: set[str] = set()
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(branches):
        if not isinstance(raw, dict):
            raise ValueError(f"Branch entry at index {idx} must be an object.")
        name = str(raw.get("name", "")).strip()
        if not name:
            raise ValueError(f"Branch entry at index {idx} is missing 'name'.")
        if name in seen:
            raise ValueError(f"Duplicate branch name '{name}'.")
        seen.add(name)
        norm.append(
            {
                "name": name,
                "files": sorted({_norm_path(f) for f in (raw.get("files") or []) if str(f).strip()}),
                "behind": max(0, int(raw.get("behind", 0) or 0)),
                "ahead": max(0, int(raw.get("ahead", 1) or 1)),
                "age_days": max(0.0, float(raw.get("age_days", 0.0) or 0.0)),
                "priority": int(raw.get("priority", 5) or 5),
                "depends_on": [str(d).strip() for d in (raw.get("depends_on") or []) if str(d).strip()],
                "ci_green": bool(raw.get("ci_green", True)),
            }
        )
    return norm


def analyze_branch_drift(
    branches: list[dict[str, Any]],
    stale_behind_threshold: int = 15,
    stale_age_days: float = 14.0,
) -> dict[str, Any]:
    """Assess staleness, commits behind main, and pairwise overlap risk across branches."""
    norm = _normalize_branches(branches)
    file_sets = {b["name"]: set(b["files"]) for b in norm}
    reports: list[dict[str, Any]] = []

    for b in norm:
        overlaps: list[dict[str, Any]] = []
        for other in norm:
            if other["name"] == b["name"]:
                continue
            shared = sorted(file_sets[b["name"]] & file_sets[other["name"]])
            if shared:
                overlaps.append({"branch": other["name"], "shared_files": shared})
        stale = b["behind"] >= stale_behind_threshold or b["age_days"] >= stale_age_days
        risk_score = round(
            b["behind"] * 0.4 + b["age_days"] * 0.5 + len(overlaps) * 3.0 + (0.0 if b["ci_green"] else 4.0),
            2,
        )
        level = "high" if risk_score >= 12.0 else ("medium" if risk_score >= 5.0 else "low")
        reports.append(
            {
                "name": b["name"],
                "behind": b["behind"],
                "age_days": b["age_days"],
                "ci_green": b["ci_green"],
                "stale": stale,
                "overlap_branch_count": len(overlaps),
                "overlaps": overlaps,
                "drift_risk_score": risk_score,
                "risk_level": level,
            }
        )

    reports.sort(key=lambda r: (-r["drift_risk_score"], r["name"]))
    return {
        "branch_count": len(reports),
        "stale_count": sum(1 for r in reports if r["stale"]),
        "high_risk_count": sum(1 for r in reports if r["risk_level"] == "high"),
        "branches": reports,
    }


def simulate_release_train(
    branches: list[dict[str, Any]],
    max_train_size: int | None = None,
    require_ci_green: bool = True,
) -> dict[str, Any]:
    """Simulate optimal branch merge ordering honoring dependencies and minimizing overlap cost."""
    norm = _normalize_branches(branches)
    by_name = {b["name"]: b for b in norm}
    eligible: list[str] = []
    deferred: list[dict[str, str]] = []

    for b in norm:
        if require_ci_green and not b["ci_green"]:
            deferred.append({"name": b["name"], "reason": "CI is not green."})
        else:
            eligible.append(b["name"])

    eligible_set = set(eligible)
    merged: list[str] = []
    merged_files: set[str] = set()
    remaining = list(eligible)
    sequence: list[dict[str, Any]] = []
    total_conflict_cost = 0

    while remaining:
        ready = [
            name for name in remaining
            if all(dep in merged or dep not in eligible_set for dep in by_name[name]["depends_on"])
        ]
        if not ready:
            for name in sorted(remaining):
                deferred.append({"name": name, "reason": "Blocked by dependency cycle or deferred dependency."})
            break

        def pick_key(name: str) -> tuple[int, int, int, str]:
            b = by_name[name]
            overlap_now = len(set(b["files"]) & merged_files)
            return (overlap_now, b["priority"], -b["behind"], name)

        ready.sort(key=pick_key)
        chosen = ready[0]
        if max_train_size is not None and len(merged) >= max_train_size:
            for name in sorted(remaining):
                deferred.append({"name": name, "reason": f"Deferred past max_train_size={max_train_size}."})
            break

        binfo = by_name[chosen]
        shared_with_train = sorted(set(binfo["files"]) & merged_files)
        cost = len(shared_with_train)
        total_conflict_cost += cost
        merged.append(chosen)
        merged_files |= set(binfo["files"])
        remaining.remove(chosen)
        sequence.append(
            {
                "order": len(sequence) + 1,
                "name": chosen,
                "priority": binfo["priority"],
                "overlap_files_with_prior": shared_with_train,
                "estimated_conflict_cost": cost,
            }
        )

    return {
        "train_size": len(sequence),
        "deferred_count": len(deferred),
        "total_conflict_cost": total_conflict_cost,
        "merge_order": [s["name"] for s in sequence],
        "sequence": sequence,
        "deferred": deferred,
    }


def estimate_cherry_pick_lag(
    source_commits: list[dict[str, Any]],
    release_shas: list[str],
    release_branch: str = "release/current",
) -> dict[str, Any]:
    """Identify commits missing from a release branch and measure cherry-pick lag."""
    if not isinstance(source_commits, list):
        raise ValueError("'source_commits' must be a list of commit objects.")
    if not isinstance(release_shas, list):
        raise ValueError("'release_shas' must be a list of SHA strings.")

    present = {str(s).strip() for s in release_shas if str(s).strip()}
    missing: list[dict[str, Any]] = []
    for commit in source_commits:
        sha = str(commit.get("sha", "")).strip()
        if not sha or sha in present:
            continue
        age_days = float(commit.get("age_days", 0.0) or 0.0)
        labels = [str(l).lower() for l in (commit.get("labels") or [])]
        urgent = "hotfix" in labels or "security" in labels or "critical" in labels
        missing.append(
            {
                "sha": sha,
                "subject": str(commit.get("subject", "")),
                "age_days": age_days,
                "urgent": urgent,
            }
        )

    missing.sort(key=lambda item: (0 if item["urgent"] else 1, -item["age_days"], item["sha"]))
    max_lag = max((m["age_days"] for m in missing), default=0.0)
    return {
        "release_branch": release_branch,
        "source_commit_count": len(source_commits),
        "missing_count": len(missing),
        "urgent_missing_count": sum(1 for m in missing if m["urgent"]),
        "max_lag_days": round(max_lag, 1),
        "missing_commits": missing,
    }


def render_train_plan(
    branches: list[dict[str, Any]],
    max_train_size: int | None = None,
    require_ci_green: bool = True,
) -> dict[str, Any]:
    """Render a Markdown release-train plan with Mermaid merge topology."""
    drift = analyze_branch_drift(branches)
    train = simulate_release_train(branches, max_train_size=max_train_size, require_ci_green=require_ci_green)

    lines = [
        "## Release Train Boarding Plan",
        "",
        f"- **Boarding Branches**: {train['train_size']} | **Deferred**: {train['deferred_count']}",
        f"- **Total Conflict Cost**: {train['total_conflict_cost']} | **Stale Branches**: {drift['stale_count']}",
        "",
        "### Merge Order",
    ]
    for step in train["sequence"]:
        ov = f" (overlap: {len(step['overlap_files_with_prior'])})" if step["overlap_files_with_prior"] else ""
        lines.append(f"{step['order']}. `{step['name']}` [p{step['priority']}]{ov}")

    if train["deferred"]:
        lines.extend(["", "### Deferred Branches"])
        for d in train["deferred"]:
            lines.append(f"- `{d['name']}`: {d['reason']}")

    mermaid = ["flowchart LR", '  train["release-train"]']
    prev = None
    for idx, name in enumerate(train["merge_order"], start=1):
        nid = f"b{idx}"
        mermaid.append(f'  {nid}["{name}"]')
        if prev:
            mermaid.append(f"  {prev} --> {nid}")
        mermaid.append(f"  {nid} --> train")
        prev = nid

    return {
        "train": train,
        "drift": drift,
        "mermaid": "\n".join(mermaid) + "\n",
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_branch_drift",
        "description": "Evaluate branch staleness, behind-commit count, and file-overlap drift risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array"},
                "stale_behind_threshold": {"type": "integer", "default": 15},
                "stale_age_days": {"type": "number", "default": 14.0},
            },
            "required": ["branches"],
        },
    },
    {
        "name": "simulate_release_train",
        "description": "Simulate optimal release-train branch merge ordering honoring dependencies and overlaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array"},
                "max_train_size": {"type": ["integer", "null"]},
                "require_ci_green": {"type": "boolean", "default": True},
            },
            "required": ["branches"],
        },
    },
    {
        "name": "estimate_cherry_pick_lag",
        "description": "Identify commits missing from a target release branch and measure cherry-pick lag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_commits": {"type": "array"},
                "release_shas": {"type": "array", "items": {"type": "string"}},
                "release_branch": {"type": "string", "default": "release/current"},
            },
            "required": ["source_commits", "release_shas"],
        },
    },
    {
        "name": "render_train_plan",
        "description": "Render a Markdown release-train plan and Mermaid merge topology diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array"},
                "max_train_size": {"type": ["integer", "null"]},
                "require_ci_green": {"type": "boolean", "default": True},
            },
            "required": ["branches"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "analyze_branch_drift":
        return analyze_branch_drift(
            branches=args["branches"],
            stale_behind_threshold=int(args.get("stale_behind_threshold", 15)),
            stale_age_days=float(args.get("stale_age_days", 14.0)),
        )
    if name == "simulate_release_train":
        return simulate_release_train(
            branches=args["branches"],
            max_train_size=args.get("max_train_size"),
            require_ci_green=bool(args.get("require_ci_green", True)),
        )
    if name == "estimate_cherry_pick_lag":
        return estimate_cherry_pick_lag(
            source_commits=args["source_commits"],
            release_shas=args["release_shas"],
            release_branch=str(args.get("release_branch", "release/current")),
        )
    if name == "render_train_plan":
        return render_train_plan(
            branches=args["branches"],
            max_train_size=args.get("max_train_size"),
            require_ci_green=bool(args.get("require_ci_green", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Release Train & Branch Merge Topology Planner MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
