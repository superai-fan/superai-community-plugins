"""Windows/Linux/macOS CI Matrix Optimizer plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-ci-mat"

DEFAULT_MULTIPLIERS = {
    "linux": 1.0,
    "windows": 2.0,
    "macos": 10.0,
}
VERSION_NUM_RE = re.compile(r"\d+")
DEFAULT_AVG_MINUTES = 5.0


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "optimize_ci_matrix",
        "description": "Prune redundant OS x runtime jobs while keeping full runtime coverage on primary OS and boundary versions on secondary OSes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "oses": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Runner OS labels (e.g. ubuntu-24.04, windows-2022, macos-14).",
                },
                "runtimes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Runtime versions (e.g. 3.11, 3.12, 3.13 or 18, 20, 22).",
                },
                "primary_os": {
                    "type": "string",
                    "description": "Primary OS that runs every runtime version (defaults to first Linux OS or first entry).",
                },
                "include_min_on_all": {
                    "type": "boolean",
                    "description": "Keep minimum runtime on all OSes in addition to max (default true).",
                },
                "avg_job_minutes": {
                    "type": "number",
                    "description": "Average duration per job in minutes (default 5.0).",
                },
                "custom_multipliers": {
                    "type": "object",
                    "description": "Optional OS family billing multipliers overriding defaults (linux=1, windows=2, macos=10).",
                },
            },
            "required": ["oses", "runtimes"],
        },
    },
    {
        "name": "estimate_matrix_cost",
        "description": "Estimate raw minutes, billed runner minutes, and per-OS cost share for explicit CI matrix jobs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of job objects with os, runtime, and optional minutes.",
                },
                "avg_job_minutes": {
                    "type": "number",
                    "description": "Default job duration in minutes (default 5.0).",
                },
                "custom_multipliers": {
                    "type": "object",
                    "description": "Optional OS family billing multipliers.",
                },
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "audit_matrix_coverage",
        "description": "Audit explicit CI matrix jobs for duplicate entries, missing OS/runtime coverage, and floating OS tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of job objects with os and runtime.",
                },
                "required_oses": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Expected OS labels that must appear at least once.",
                },
                "required_runtimes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Expected runtime versions that must appear at least once.",
                },
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "render_matrix_yaml",
        "description": "Render a clean declarative CI matrix YAML block from explicit jobs or an optimized plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of job objects with os and runtime.",
                },
                "runtime_key": {
                    "type": "string",
                    "description": "Key name for runtime in emitted YAML (default python-version).",
                },
                "fail_fast": {
                    "type": "boolean",
                    "description": "Set fail-fast flag (default false).",
                },
            },
            "required": ["jobs"],
        },
    },
]


def _os_family(label: str) -> str:
    low = label.strip().lower()
    if any(tok in low for tok in ("win", "msvc")):
        return "windows"
    if any(tok in low for tok in ("mac", "darwin", "osx")):
        return "macos"
    return "linux"


def _version_sort_key(ver: str) -> tuple[Any, ...]:
    nums = [int(n) for n in VERSION_NUM_RE.findall(ver)]
    return (tuple(nums), ver)


def _multiplier_for(os_label: str, custom: dict[str, Any] | None = None) -> float:
    merged = dict(DEFAULT_MULTIPLIERS)
    if isinstance(custom, dict):
        for k, v in custom.items():
            merged[str(k).strip().lower()] = float(v)
    low = os_label.strip().lower()
    if low in merged:
        return merged[low]
    return merged.get(_os_family(low), 1.0)


def _validate_jobs(jobs: Any) -> list[dict[str, Any]]:
    if not isinstance(jobs, list):
        raise ValueError("jobs must be a list of objects")
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(jobs):
        if not isinstance(item, dict):
            raise ValueError(f"job at index {idx} must be an object")
        os_name = str(item.get("os", "")).strip()
        runtime = str(item.get("runtime", "")).strip()
        if not os_name or not runtime:
            raise ValueError(f"job at index {idx} must include non-empty os and runtime")
        rec: dict[str, Any] = {"os": os_name, "runtime": runtime}
        if "minutes" in item and item["minutes"] is not None:
            mins = float(item["minutes"])
            if mins <= 0:
                raise ValueError(f"job at index {idx} minutes must be positive")
            rec["minutes"] = mins
        normalized.append(rec)
    return normalized


def estimate_matrix_cost(
    jobs: list[dict[str, Any]],
    avg_job_minutes: float = DEFAULT_AVG_MINUTES,
    custom_multipliers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute raw minutes, billed runner minutes, and OS family breakdown."""
    norm_jobs = _validate_jobs(jobs)
    if avg_job_minutes <= 0:
        raise ValueError("avg_job_minutes must be positive")

    raw_total = 0.0
    billed_total = 0.0
    by_family: dict[str, dict[str, float]] = {}

    for job in norm_jobs:
        mins = float(job.get("minutes", avg_job_minutes))
        mult = _multiplier_for(job["os"], custom_multipliers)
        billed = mins * mult
        fam = _os_family(job["os"])
        raw_total += mins
        billed_total += billed
        bucket = by_family.setdefault(fam, {"jobs": 0.0, "raw_minutes": 0.0, "billed_minutes": 0.0})
        bucket["jobs"] += 1.0
        bucket["raw_minutes"] += mins
        bucket["billed_minutes"] += billed

    breakdown: dict[str, dict[str, Any]] = {}
    for fam, vals in sorted(by_family.items()):
        share = (vals["billed_minutes"] / billed_total * 100.0) if billed_total > 0 else 0.0
        breakdown[fam] = {
            "jobs": int(vals["jobs"]),
            "raw_minutes": round(vals["raw_minutes"], 2),
            "billed_minutes": round(vals["billed_minutes"], 2),
            "cost_share_pct": round(share, 1),
        }

    return {
        "job_count": len(norm_jobs),
        "raw_minutes": round(raw_total, 2),
        "billed_minutes": round(billed_total, 2),
        "by_os_family": breakdown,
    }


def optimize_ci_matrix(
    oses: list[str],
    runtimes: list[str],
    primary_os: str | None = None,
    include_min_on_all: bool = True,
    avg_job_minutes: float = DEFAULT_AVG_MINUTES,
    custom_multipliers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Prune redundant cross-OS jobs while keeping boundary runtime coverage."""
    if not isinstance(oses, list) or not oses or not all(isinstance(o, str) and o.strip() for o in oses):
        raise ValueError("oses must be a non-empty list of strings")
    if not isinstance(runtimes, list) or not runtimes or not all(isinstance(r, str) and r.strip() for r in runtimes):
        raise ValueError("runtimes must be a non-empty list of strings")

    unique_oses = list(dict.fromkeys(o.strip() for o in oses))
    sorted_runtimes = sorted(dict.fromkeys(r.strip() for r in runtimes), key=_version_sort_key)
    if primary_os and primary_os.strip() in unique_oses:
        chosen_primary = primary_os.strip()
    else:
        linux_oses = [o for o in unique_oses if _os_family(o) == "linux"]
        chosen_primary = linux_oses[0] if linux_oses else unique_oses[0]

    min_rt = sorted_runtimes[0]
    max_rt = sorted_runtimes[-1]
    full_jobs = [{"os": os_name, "runtime": rt} for os_name in unique_oses for rt in sorted_runtimes]

    kept_jobs: list[dict[str, str]] = []
    pruned_jobs: list[dict[str, str]] = []
    for os_name in unique_oses:
        for rt in sorted_runtimes:
            keep = False
            if os_name == chosen_primary:
                keep = True
            elif rt == max_rt:
                keep = True
            elif include_min_on_all and rt == min_rt:
                keep = True
            entry = {"os": os_name, "runtime": rt}
            if keep:
                kept_jobs.append(entry)
            else:
                pruned_jobs.append(entry)

    before = estimate_matrix_cost(full_jobs, avg_job_minutes, custom_multipliers)
    after = estimate_matrix_cost(kept_jobs, avg_job_minutes, custom_multipliers)
    saved_billed = round(before["billed_minutes"] - after["billed_minutes"], 2)
    saved_pct = round((saved_billed / before["billed_minutes"] * 100.0) if before["billed_minutes"] > 0 else 0.0, 1)

    return {
        "primary_os": chosen_primary,
        "min_runtime": min_rt,
        "max_runtime": max_rt,
        "full_job_count": len(full_jobs),
        "optimized_job_count": len(kept_jobs),
        "pruned_job_count": len(pruned_jobs),
        "kept_jobs": kept_jobs,
        "pruned_jobs": pruned_jobs,
        "cost_before": before,
        "cost_after": after,
        "saved_billed_minutes": saved_billed,
        "saved_cost_pct": saved_pct,
    }


def audit_matrix_coverage(
    jobs: list[dict[str, Any]],
    required_oses: list[str] | None = None,
    required_runtimes: list[str] | None = None,
) -> dict[str, Any]:
    """Audit explicit CI jobs for duplicates, missing coverage, and floating tags."""
    norm_jobs = _validate_jobs(jobs)
    findings: list[dict[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    covered_oses: set[str] = set()
    covered_rts: set[str] = set()

    for job in norm_jobs:
        pair = (job["os"], job["runtime"])
        covered_oses.add(job["os"])
        covered_rts.add(job["runtime"])
        if pair in seen_pairs:
            findings.append(
                {
                    "code": "DUPLICATE_MATRIX_JOB",
                    "severity": "warning",
                    "target": f"{job['os']}@{job['runtime']}",
                    "message": "Duplicate OS/runtime combination wastes runner capacity.",
                }
            )
        else:
            seen_pairs.add(pair)
        if job["os"].lower().endswith("-latest"):
            findings.append(
                {
                    "code": "FLOATING_OS_TAG",
                    "severity": "info",
                    "target": job["os"],
                    "message": f"Floating runner label '{job['os']}' may shift silently; consider pinning.",
                }
            )

    for req_os in required_oses or []:
        if req_os not in covered_oses:
            findings.append(
                {
                    "code": "MISSING_REQUIRED_OS",
                    "severity": "error",
                    "target": req_os,
                    "message": f"Required OS '{req_os}' has no jobs in matrix.",
                }
            )
    for req_rt in required_runtimes or []:
        if req_rt not in covered_rts:
            findings.append(
                {
                    "code": "MISSING_REQUIRED_RUNTIME",
                    "severity": "error",
                    "target": req_rt,
                    "message": f"Required runtime '{req_rt}' has no jobs in matrix.",
                }
            )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "job_count": len(norm_jobs),
        "covered_oses": sorted(covered_oses),
        "covered_runtimes": sorted(covered_rts, key=_version_sort_key),
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def render_matrix_yaml(
    jobs: list[dict[str, Any]],
    runtime_key: str = "python-version",
    fail_fast: bool = False,
) -> dict[str, Any]:
    """Render a minimal declarative strategy.matrix YAML snippet."""
    norm_jobs = _validate_jobs(jobs)
    key = runtime_key.strip() if isinstance(runtime_key, str) and runtime_key.strip() else "python-version"
    lines = [
        "strategy:",
        f"  fail-fast: {'true' if fail_fast else 'false'}",
        "  matrix:",
        "    include:",
    ]
    for job in norm_jobs:
        lines.append(f"      - os: {job['os']}")
        lines.append(f"        {key}: \"{job['runtime']}\"")
    yaml_text = "\n".join(lines) + "\n"
    return {"job_count": len(norm_jobs), "runtime_key": key, "yaml": yaml_text}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "optimize_ci_matrix":
        return optimize_ci_matrix(
            oses=args["oses"],
            runtimes=args["runtimes"],
            primary_os=args.get("primary_os"),
            include_min_on_all=bool(args.get("include_min_on_all", True)),
            avg_job_minutes=float(args.get("avg_job_minutes", DEFAULT_AVG_MINUTES)),
            custom_multipliers=args.get("custom_multipliers"),
        )
    if name == "estimate_matrix_cost":
        return estimate_matrix_cost(
            jobs=args["jobs"],
            avg_job_minutes=float(args.get("avg_job_minutes", DEFAULT_AVG_MINUTES)),
            custom_multipliers=args.get("custom_multipliers"),
        )
    if name == "audit_matrix_coverage":
        return audit_matrix_coverage(
            jobs=args["jobs"],
            required_oses=args.get("required_oses"),
            required_runtimes=args.get("required_runtimes"),
        )
    if name == "render_matrix_yaml":
        return render_matrix_yaml(
            jobs=args["jobs"],
            runtime_key=args.get("runtime_key", "python-version"),
            fail_fast=bool(args.get("fail_fast", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Windows/Linux/macOS CI Matrix Optimizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
