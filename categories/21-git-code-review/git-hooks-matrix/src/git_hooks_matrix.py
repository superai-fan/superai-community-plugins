"""Local Git hooks vs CI workflow parity matrix auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-git-hooks-matrix"

CANONICAL_ALIASES: dict[str, str] = {
    "ruff": "ruff",
    "ruff-lint": "ruff",
    "ruff-check": "ruff",
    "ruff-format": "ruff-format",
    "black": "black",
    "flake8": "flake8",
    "isort": "isort",
    "mypy": "mypy",
    "pyright": "pyright",
    "pytest": "pytest",
    "unit-tests": "pytest",
    "test-unit": "pytest",
    "integration-tests": "integration-tests",
    "e2e": "e2e",
    "eslint": "eslint",
    "prettier": "prettier",
    "tsc": "typecheck",
    "typecheck": "typecheck",
    "bandit": "security-scan",
    "semgrep": "security-scan",
    "gitleaks": "secret-scan",
    "secret-scan": "secret-scan",
    "clippy": "clippy",
    "cargo-test": "cargo-test",
    "golangci-lint": "golangci-lint",
    "go-test": "go-test",
}

FAST_CHECK_CANDIDATES = {"ruff", "ruff-format", "black", "flake8", "isort", "eslint", "prettier", "secret-scan"}
SLOW_CHECK_HINTS = {"pytest", "integration-tests", "e2e", "cargo-test", "go-test"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_hook_ci_parity",
        "description": "Compare local Git hooks and CI jobs by canonical check key to find gaps and drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "local_hooks": {"type": "array", "items": {"type": "object"}},
                "ci_jobs": {"type": "array", "items": {"type": "object"}},
                "slow_threshold_s": {"type": "number"},
            },
            "required": ["local_hooks", "ci_jobs"],
        },
    },
    {
        "name": "audit_slow_hooks",
        "description": "Identify slow local pre-commit hooks that should move to pre-push or CI-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "local_hooks": {"type": "array", "items": {"type": "object"}},
                "max_pre_commit_s": {"type": "number"},
                "max_pre_push_s": {"type": "number"},
            },
            "required": ["local_hooks"],
        },
    },
    {
        "name": "score_parity_maturity",
        "description": "Score overall local-vs-CI parity, fast feedback coverage, and CI enforcement coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "local_hooks": {"type": "array", "items": {"type": "object"}},
                "ci_jobs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["local_hooks", "ci_jobs"],
        },
    },
    {
        "name": "render_parity_matrix",
        "description": "Render a Markdown parity matrix table with recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "local_hooks": {"type": "array", "items": {"type": "object"}},
                "ci_jobs": {"type": "array", "items": {"type": "object"}},
                "repo_name": {"type": "string"},
            },
            "required": ["local_hooks", "ci_jobs"],
        },
    },
]


def _canonical_key(raw_id: str, tool_override: str | None = None) -> str:
    candidate = (tool_override or raw_id).strip().lower().replace("_", "-")
    if candidate in CANONICAL_ALIASES:
        return CANONICAL_ALIASES[candidate]
    for token, canon in CANONICAL_ALIASES.items():
        if token in candidate:
            return canon
    return candidate


def _normalize_check(raw: dict[str, Any], default_stage: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each check entry must be a JSON object.")
    cid = str(raw.get("id", raw.get("name", ""))).strip()
    if not cid:
        raise ValueError("Each check entry requires a non-empty 'id' or 'name'.")
    tool = str(raw.get("tool", "")).strip() or None
    key = _canonical_key(cid, tool_override=tool)
    stage = str(raw.get("stage", default_stage)).strip().lower() or default_stage
    duration_s = max(0.0, float(raw.get("duration_s", 0.0)))
    version = str(raw.get("version", "")).strip()
    flags = [str(f).strip() for f in (raw.get("args") or raw.get("flags") or []) if str(f).strip()]
    return {
        "id": cid,
        "key": key,
        "stage": stage,
        "duration_s": round(duration_s, 1),
        "version": version,
        "flags": sorted(flags),
        "required": bool(raw.get("required", True)),
    }


def compare_hook_ci_parity(
    local_hooks: list[dict[str, Any]],
    ci_jobs: list[dict[str, Any]],
    slow_threshold_s: float = 15.0,
) -> dict[str, Any]:
    """Build a parity comparison matrix between local hooks and CI workflow jobs."""
    if not isinstance(local_hooks, list) or not isinstance(ci_jobs, list):
        raise ValueError("'local_hooks' and 'ci_jobs' must be lists of check objects.")
    slow_s = max(0.1, float(slow_threshold_s))
    local_map: dict[str, dict[str, Any]] = {}
    ci_map: dict[str, dict[str, Any]] = {}

    for item in local_hooks:
        norm = _normalize_check(item, default_stage="pre-commit")
        local_map[norm["key"]] = norm
    for item in ci_jobs:
        norm = _normalize_check(item, default_stage="ci")
        ci_map[norm["key"]] = norm

    all_keys = sorted(set(local_map) | set(ci_map))
    rows: list[dict[str, Any]] = []
    drift_warnings: list[str] = []

    for key in all_keys:
        loc = local_map.get(key)
        ci = ci_map.get(key)
        if loc and ci:
            version_drift = bool(loc["version"] and ci["version"] and loc["version"] != ci["version"])
            flag_drift = bool((loc["flags"] or ci["flags"]) and loc["flags"] != ci["flags"])
            if version_drift or flag_drift:
                status = "drifted"
                reason_parts = []
                if version_drift:
                    reason_parts.append(f"version {loc['version']} vs {ci['version']}")
                if flag_drift:
                    reason_parts.append("arg flags differ")
                note = "Drift detected: " + ", ".join(reason_parts) + "."
                drift_warnings.append(f"{key}: {note}")
            elif loc["stage"] == "pre-commit" and (loc["duration_s"] >= slow_s or key in SLOW_CHECK_HINTS and loc["duration_s"] >= 8.0):
                status = "duplicate_slow"
                note = f"Slow check ({loc['duration_s']}s) runs on both pre-commit and CI; consider pre-push or CI-only."
            else:
                status = "aligned"
                note = "Enforced both locally and in CI."
        elif ci and not loc:
            if key in FAST_CHECK_CANDIDATES or (ci["duration_s"] > 0 and ci["duration_s"] <= 5.0):
                status = "missing_local_fast"
                note = "Fast CI check is missing locally; add pre-commit hook for quicker feedback."
            else:
                status = "ci_only"
                note = "Runs in CI only (acceptable for slower checks)."
        else:
            status = "local_only"
            note = "Local hook has no CI counterpart; developers can bypass it with --no-verify."

        rows.append(
            {
                "check": key,
                "local_id": loc["id"] if loc else None,
                "local_stage": loc["stage"] if loc else None,
                "local_duration_s": loc["duration_s"] if loc else None,
                "ci_id": ci["id"] if ci else None,
                "ci_duration_s": ci["duration_s"] if ci else None,
                "status": status,
                "note": note,
            }
        )

    counts = {
        "aligned": sum(1 for r in rows if r["status"] == "aligned"),
        "drifted": sum(1 for r in rows if r["status"] == "drifted"),
        "duplicate_slow": sum(1 for r in rows if r["status"] == "duplicate_slow"),
        "missing_local_fast": sum(1 for r in rows if r["status"] == "missing_local_fast"),
        "ci_only": sum(1 for r in rows if r["status"] == "ci_only"),
        "local_only": sum(1 for r in rows if r["status"] == "local_only"),
    }
    return {
        "total_checks": len(rows),
        "counts": counts,
        "drift_warnings": drift_warnings,
        "matrix": rows,
    }


def audit_slow_hooks(
    local_hooks: list[dict[str, Any]],
    max_pre_commit_s: float = 10.0,
    max_pre_push_s: float = 60.0,
) -> dict[str, Any]:
    """Flag slow local hooks that add friction to commits or pushes."""
    if not isinstance(local_hooks, list):
        raise ValueError("'local_hooks' must be a list of hook objects.")
    commit_cap = max(0.5, float(max_pre_commit_s))
    push_cap = max(commit_cap, float(max_pre_push_s))
    offenders: list[dict[str, Any]] = []
    total_pre_commit_s = 0.0

    for item in local_hooks:
        norm = _normalize_check(item, default_stage="pre-commit")
        if norm["stage"] == "pre-commit":
            total_pre_commit_s += norm["duration_s"]
            if norm["duration_s"] > commit_cap:
                target = "pre-push" if norm["duration_s"] <= push_cap else "ci_only"
                offenders.append(
                    {
                        "id": norm["id"],
                        "check": norm["key"],
                        "stage": norm["stage"],
                        "duration_s": norm["duration_s"],
                        "limit_s": commit_cap,
                        "recommendation": f"Move '{norm['id']}' from pre-commit to {target}.",
                    }
                )
        elif norm["stage"] == "pre-push" and norm["duration_s"] > push_cap:
            offenders.append(
                {
                    "id": norm["id"],
                    "check": norm["key"],
                    "stage": norm["stage"],
                    "duration_s": norm["duration_s"],
                    "limit_s": push_cap,
                    "recommendation": f"Move '{norm['id']}' from pre-push to ci_only.",
                }
            )

    offenders.sort(key=lambda o: (-o["duration_s"], o["id"]))
    return {
        "hook_count": len(local_hooks),
        "total_pre_commit_s": round(total_pre_commit_s, 1),
        "offender_count": len(offenders),
        "passed": len(offenders) == 0,
        "offenders": offenders,
    }


def score_parity_maturity(
    local_hooks: list[dict[str, Any]],
    ci_jobs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute a 0-100 parity maturity score and coverage indicators."""
    parity = compare_hook_ci_parity(local_hooks, ci_jobs)
    c = parity["counts"]
    total = parity["total_checks"]
    if total == 0:
        return {
            "parity_score": 100.0,
            "grade": "A",
            "ci_enforcement_pct": 100.0,
            "fast_local_coverage_pct": 100.0,
            "counts": c,
        }

    ci_enforced = total - c["local_only"]
    ci_pct = round((ci_enforced / total) * 100.0, 1)
    fast_denom = max(1, c["aligned"] + c["drifted"] + c["missing_local_fast"])
    fast_pct = round(((c["aligned"] + c["drifted"]) / fast_denom) * 100.0, 1)

    penalties = c["local_only"] * 18.0 + c["drifted"] * 12.0 + c["missing_local_fast"] * 8.0 + c["duplicate_slow"] * 10.0
    score = round(max(0.0, 100.0 - penalties / max(1.0, total / 3.0)), 1)
    grade = "A" if score >= 90 else ("B" if score >= 80 else ("C" if score >= 70 else ("D" if score >= 60 else "F")))
    return {
        "parity_score": score,
        "grade": grade,
        "ci_enforcement_pct": ci_pct,
        "fast_local_coverage_pct": fast_pct,
        "counts": c,
    }


def render_parity_matrix(
    local_hooks: list[dict[str, Any]],
    ci_jobs: list[dict[str, Any]],
    repo_name: str = "repository",
) -> dict[str, Any]:
    """Render a Markdown parity matrix and recommendations."""
    parity = compare_hook_ci_parity(local_hooks, ci_jobs)
    maturity = score_parity_maturity(local_hooks, ci_jobs)
    lines = [
        f"# Local vs CI Parity Matrix: {repo_name}",
        "",
        f"- Parity score: **{maturity['parity_score']} / 100** (Grade **{maturity['grade']}**)",
        f"- CI enforcement coverage: **{maturity['ci_enforcement_pct']}%**",
        f"- Fast local feedback coverage: **{maturity['fast_local_coverage_pct']}%**",
        "",
        "| Check | Local | CI | Status | Note |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in parity["matrix"]:
        loc_txt = f"`{row['local_id']}` ({row['local_stage']}, {row['local_duration_s']}s)" if row["local_id"] else "-"
        ci_txt = f"`{row['ci_id']}` ({row['ci_duration_s']}s)" if row["ci_id"] else "-"
        lines.append(f"| `{row['check']}` | {loc_txt} | {ci_txt} | {row['status']} | {row['note']} |")

    return {
        "repo_name": repo_name,
        "parity_score": maturity["parity_score"],
        "grade": maturity["grade"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-hooks-matrix."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compare_hook_ci_parity":
        return compare_hook_ci_parity(
            local_hooks=args.get("local_hooks", []),
            ci_jobs=args.get("ci_jobs", []),
            slow_threshold_s=float(args.get("slow_threshold_s", 15.0)),
        )
    if name == "audit_slow_hooks":
        return audit_slow_hooks(
            local_hooks=args.get("local_hooks", []),
            max_pre_commit_s=float(args.get("max_pre_commit_s", 10.0)),
            max_pre_push_s=float(args.get("max_pre_push_s", 60.0)),
        )
    if name == "score_parity_maturity":
        return score_parity_maturity(
            local_hooks=args.get("local_hooks", []),
            ci_jobs=args.get("ci_jobs", []),
        )
    if name == "render_parity_matrix":
        return render_parity_matrix(
            local_hooks=args.get("local_hooks", []),
            ci_jobs=args.get("ci_jobs", []),
            repo_name=str(args.get("repo_name", "repository")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_hooks_matrix", description="Local vs CI parity matrix auditor CLI")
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
