"""Safe Multi-Commit Revert & Rollback Planner (git-revert-plan).

Pure Python 3.12 stdlib implementation providing:
- Commit history normalization and reverse-topological revert sequencing
- Downstream non-target overlapping commit detector
- Schema-migration, merge-parent, and security hazard auditor
- Actionable Markdown rollback runbook and verification checklist builder
"""

from __future__ import annotations

import argparse
import json
from typing import Any

PLUGIN_ID = "superai-git-revert-plan"


def _norm_path(path: str) -> str:
    return str(path).replace("\\", "/").strip().lstrip("/")


def _normalize_commits(commits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(commits, list) or not commits:
        raise ValueError("'commits' must be a non-empty list of commit objects.")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(commits):
        if not isinstance(raw, dict):
            raise ValueError(f"Commit entry at index {idx} must be an object.")
        sha = str(raw.get("sha", "")).strip()
        if not sha:
            raise ValueError(f"Commit entry at index {idx} is missing 'sha'.")
        if sha in seen:
            raise ValueError(f"Duplicate commit sha '{sha}'.")
        seen.add(sha)
        parents = [str(p).strip() for p in (raw.get("parents") or []) if str(p).strip()]
        files = sorted({_norm_path(f) for f in (raw.get("files") or []) if str(f).strip()})
        out.append(
            {
                "sha": sha,
                "order": idx,
                "subject": str(raw.get("subject") or ""),
                "parents": parents,
                "files": files,
                "is_merge": len(parents) > 1 or bool(raw.get("is_merge", False)),
            }
        )
    return out


def plan_revert_sequence(
    commits: list[dict[str, Any]],
    target_shas: list[str],
) -> dict[str, Any]:
    """Order target commits newest-first for clean sequential reverting."""
    if not isinstance(target_shas, list) or not target_shas:
        raise ValueError("'target_shas' must be a non-empty list of SHA strings.")

    norm = _normalize_commits(commits)
    by_sha = {c["sha"]: c for c in norm}
    targets: list[str] = []
    missing: list[str] = []
    for sha in target_shas:
        clean = str(sha).strip()
        if not clean:
            continue
        if clean not in by_sha:
            missing.append(clean)
        elif clean not in targets:
            targets.append(clean)

    # Sort descending by commit order (newest first)
    targets.sort(key=lambda s: -by_sha[s]["order"])
    steps: list[dict[str, Any]] = []
    for idx, sha in enumerate(targets, start=1):
        c = by_sha[sha]
        cmd = f"git revert --no-edit -m 1 {sha}" if c["is_merge"] else f"git revert --no-edit {sha}"
        steps.append(
            {
                "step": idx,
                "sha": sha,
                "subject": c["subject"],
                "is_merge": c["is_merge"],
                "files": c["files"],
                "command": cmd,
            }
        )

    return {
        "target_count": len(steps),
        "missing_shas": missing,
        "revert_order": targets,
        "steps": steps,
    }


def detect_downstream_conflicts(
    commits: list[dict[str, Any]],
    target_shas: list[str],
) -> dict[str, Any]:
    """Identify non-target later commits touching files modified by target reverts."""
    norm = _normalize_commits(commits)
    by_sha = {c["sha"]: c for c in norm}
    target_set = {str(s).strip() for s in target_shas if str(s).strip() in by_sha}
    if not target_set:
        raise ValueError("No valid target_shas found in commits.")

    earliest_target_order = min(by_sha[s]["order"] for s in target_set)
    target_files: dict[str, list[str]] = {}
    for sha in target_set:
        for fpath in by_sha[sha]["files"]:
            target_files.setdefault(fpath, []).append(sha)

    downstream_hits: list[dict[str, Any]] = []
    for c in norm:
        if c["order"] <= earliest_target_order or c["sha"] in target_set:
            continue
        overlap_files: list[str] = []
        blocked_targets: set[str] = set()
        for fpath in c["files"]:
            if fpath in target_files:
                for tsha in target_files[fpath]:
                    if by_sha[tsha]["order"] < c["order"]:
                        overlap_files.append(fpath)
                        blocked_targets.add(tsha)
        if overlap_files:
            downstream_hits.append(
                {
                    "downstream_sha": c["sha"],
                    "subject": c["subject"],
                    "overlapping_files": sorted(set(overlap_files)),
                    "depends_on_targets": sorted(blocked_targets),
                }
            )

    return {
        "conflict_count": len(downstream_hits),
        "has_downstream_conflicts": bool(downstream_hits),
        "downstream_commits": downstream_hits,
    }


def audit_revert_hazards(
    commits: list[dict[str, Any]],
    target_shas: list[str],
) -> dict[str, Any]:
    """Flag schema migrations, merge commits, and security-sensitive files in target reverts."""
    norm = _normalize_commits(commits)
    by_sha = {c["sha"]: c for c in norm}
    hazards: list[dict[str, Any]] = []

    for sha in target_shas:
        clean = str(sha).strip()
        if clean not in by_sha:
            continue
        c = by_sha[clean]
        if c["is_merge"]:
            hazards.append(
                {
                    "sha": clean,
                    "severity": "warning",
                    "rule": "merge_commit_revert",
                    "detail": "Merge commit requires explicit mainline parent (-m 1) and may affect multiple features.",
                }
            )
        if any("migration" in f.lower() or f.lower().endswith(".sql") for f in c["files"]):
            hazards.append(
                {
                    "sha": clean,
                    "severity": "error",
                    "rule": "irreversible_migration",
                    "detail": "Touches database migration or SQL file; reverting code alone can break schema parity.",
                }
            )
        if any(tok in f.lower() for f in c["files"] for tok in ("auth", "security", "crypto", "permission")):
            hazards.append(
                {
                    "sha": clean,
                    "severity": "warning",
                    "rule": "security_surface",
                    "detail": "Modifies auth/security paths; confirm revert does not reintroduce vulnerability.",
                }
            )

    err_count = sum(1 for h in hazards if h["severity"] == "error")
    warn_count = sum(1 for h in hazards if h["severity"] == "warning")
    risk = "high" if err_count > 0 else ("medium" if warn_count > 0 else "low")
    return {
        "risk_level": risk,
        "hazard_count": len(hazards),
        "error_count": err_count,
        "warning_count": warn_count,
        "hazards": hazards,
    }


def build_rollback_checklist(
    commits: list[dict[str, Any]],
    target_shas: list[str],
    service_name: str = "service",
) -> dict[str, Any]:
    """Generate a combined Markdown rollback runbook and safety checklist."""
    seq = plan_revert_sequence(commits, target_shas)
    down = detect_downstream_conflicts(commits, target_shas)
    haz = audit_revert_hazards(commits, target_shas)

    go_status = "CAUTION" if (down["has_downstream_conflicts"] or haz["hazard_count"] > 0) else "READY"
    if haz["error_count"] > 0:
        go_status = "BLOCKED"

    lines = [
        f"## Rollback Plan: `{service_name}` — `{go_status}`",
        "",
        f"- **Commits to Revert**: {seq['target_count']} | **Downstream Overlaps**: {down['conflict_count']}",
        f"- **Hazard Risk**: `{haz['risk_level']}` (errors: {haz['error_count']}, warnings: {haz['warning_count']})",
        "",
        "### Revert Command Sequence",
    ]
    for st in seq["steps"]:
        lines.append(f"{st['step']}. `{st['command']}`  # {st['subject']}")

    if down["downstream_commits"]:
        lines.extend(["", "### Downstream Overlap Warnings"])
        for item in down["downstream_commits"]:
            lines.append(
                f"- `{item['downstream_sha']}` overlaps {', '.join(item['overlapping_files'])} with {', '.join(item['depends_on_targets'])}"
            )

    if haz["hazards"]:
        lines.extend(["", "### Hazards"])
        for h in haz["hazards"]:
            lines.append(f"- [{h['severity'].upper()}] `{h['sha']}` (`{h['rule']}`): {h['detail']}")

    lines.extend(
        [
            "",
            "### Verification Gates",
            "- [ ] Create backup branch pointing to current HEAD before reverting.",
            "- [ ] Run test suite after completing the revert sequence.",
            "- [ ] Confirm rollback telemetry/health checks in staging before production deploy.",
        ]
    )

    return {
        "status": go_status.lower(),
        "sequence": seq,
        "downstream": down,
        "hazards": haz,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_revert_sequence",
        "description": "Order target commits newest-first for clean sequential reverting with merge flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "target_shas": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits", "target_shas"],
        },
    },
    {
        "name": "detect_downstream_conflicts",
        "description": "Find non-target later commits modifying files overlapped by target reverts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "target_shas": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits", "target_shas"],
        },
    },
    {
        "name": "audit_revert_hazards",
        "description": "Flag merge commits, schema migrations, and security paths in target reverts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "target_shas": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits", "target_shas"],
        },
    },
    {
        "name": "build_rollback_checklist",
        "description": "Build a Markdown rollback runbook combining sequence, overlaps, hazards, and checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "target_shas": {"type": "array", "items": {"type": "string"}},
                "service_name": {"type": "string", "default": "service"},
            },
            "required": ["commits", "target_shas"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "plan_revert_sequence":
        return plan_revert_sequence(commits=args["commits"], target_shas=args["target_shas"])
    if name == "detect_downstream_conflicts":
        return detect_downstream_conflicts(commits=args["commits"], target_shas=args["target_shas"])
    if name == "audit_revert_hazards":
        return audit_revert_hazards(commits=args["commits"], target_shas=args["target_shas"])
    if name == "build_rollback_checklist":
        return build_rollback_checklist(
            commits=args["commits"],
            target_shas=args["target_shas"],
            service_name=str(args.get("service_name", "service")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Safe Multi-Commit Revert & Rollback Planner MCP plugin")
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
