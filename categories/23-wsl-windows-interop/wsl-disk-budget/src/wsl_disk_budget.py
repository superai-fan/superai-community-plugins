#!/usr/bin/env python3
"""WSL Virtual-Disk & Cache Cleanup Planner (pure Python 3.12 stdlib).

Offline analyzer for directory-size snapshots, regenerable cache detection,
VHDX compaction headroom estimates, and safe dry-run cleanup plans.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-disk-budget"

BS = chr(92)
CACHE_TOKENS = (".cache", "pip/cache", "npm-cache", "pnpm-store", "yarn/cache", "cargo/registry", "go-build", "apt/archives")
BUILD_TOKENS = ("node_modules", "/target", "/dist", "/build", "__pycache__", ".next", ".venv", ".gradle")
LOGS_TMP_TOKENS = ("/tmp", "/var/log", "/var/tmp", "journal")
CONTAINER_TOKENS = ("/var/lib/docker", "containerd", "buildkit", "overlay2")

SAFETY_TIERS: dict[str, tuple[str, str]] = {
    "cache": ("safe", "Regenerable package or tool cache."),
    "logs_tmp": ("safe", "Ephemeral temporary files or rotated logs."),
    "build_artifact": ("review", "Rebuildable dependency or build output."),
    "container_data": ("review", "Container image/build cache; confirm no needed volumes."),
    "protected_data": ("keep", "Source, database, or unclassified data; do not auto-prune."),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_disk_usage",
        "description": (
            "Classify directory size snapshot entries into cache, logs_tmp, "
            "build_artifact, container_data, or protected_data categories."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "directories": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["directories"],
        },
    },
    {
        "name": "estimate_vhdx_compaction",
        "description": (
            "Compute reclaimable VHDX bloat from allocated virtual-disk GB, "
            "filesystem used GB, and planned cleanup GB."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vhdx_allocated_gb": {"type": "number"},
                "fs_used_gb": {"type": "number"},
                "planned_reclaim_gb": {"type": "number", "default": 0.0},
                "min_compact_trigger_gb": {"type": "number", "default": 5.0},
            },
            "required": ["vhdx_allocated_gb", "fs_used_gb"],
        },
    },
    {
        "name": "build_cleanup_plan",
        "description": (
            "Generate a safety-tiered, dry-run cleanup plan prioritizing safe "
            "regenerable caches to meet a target reclaim goal."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "directories": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "target_reclaim_gb": {"type": "number", "default": 0.0},
                "include_review_tier": {"type": "boolean", "default": True},
            },
            "required": ["directories"],
        },
    },
    {
        "name": "check_disk_budget",
        "description": (
            "Check current and projected WSL disk usage against quota thresholds "
            "and monthly growth rates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "used_gb": {"type": "number"},
                "quota_gb": {"type": "number"},
                "monthly_growth_gb": {"type": "number", "default": 0.0},
                "months": {"type": "integer", "default": 6},
            },
            "required": ["used_gb", "quota_gb"],
        },
    },
]


def _classify_path(raw_path: str) -> str:
    low = raw_path.replace(BS, "/").strip().lower()
    if any(tok in low for tok in CONTAINER_TOKENS):
        return "container_data"
    if any(tok in low for tok in CACHE_TOKENS):
        return "cache"
    if any(tok in low for tok in LOGS_TMP_TOKENS):
        return "logs_tmp"
    if any(tok in low for tok in BUILD_TOKENS):
        return "build_artifact"
    return "protected_data"


def classify_disk_usage(directories: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify directory snapshots and aggregate sizes by category."""
    if not isinstance(directories, list):
        raise ValueError("directories must be a list of objects")

    items: list[dict[str, Any]] = []
    totals_by_cat: dict[str, float] = {}
    reclaimable_safe = 0.0
    reclaimable_review = 0.0
    total_gb = 0.0

    for idx, entry in enumerate(directories):
        if not isinstance(entry, dict):
            raise ValueError(f"Directory entry at index {idx} must be an object")
        path = str(entry.get("path", "")).replace(BS, "/").strip()
        size_gb = float(entry.get("size_gb", 0.0))
        if size_gb < 0:
            raise ValueError("size_gb must be >= 0")
        cat = _classify_path(path)
        safety, note = SAFETY_TIERS[cat]
        total_gb += size_gb
        totals_by_cat[cat] = round(totals_by_cat.get(cat, 0.0) + size_gb, 3)
        if safety == "safe":
            reclaimable_safe += size_gb
        elif safety == "review":
            reclaimable_review += size_gb
        items.append({
            "path": path,
            "size_gb": round(size_gb, 3),
            "category": cat,
            "safety": safety,
            "note": note,
        })

    items.sort(key=lambda x: (-x["size_gb"], x["path"]))
    return {
        "directory_count": len(items),
        "total_gb": round(total_gb, 3),
        "reclaimable_safe_gb": round(reclaimable_safe, 3),
        "reclaimable_review_gb": round(reclaimable_review, 3),
        "totals_by_category": totals_by_cat,
        "items": items,
    }


def estimate_vhdx_compaction(
    vhdx_allocated_gb: float,
    fs_used_gb: float,
    planned_reclaim_gb: float = 0.0,
    min_compact_trigger_gb: float = 5.0,
) -> dict[str, Any]:
    """Estimate VHDX sparse compaction headroom before and after cleanup."""
    if vhdx_allocated_gb <= 0 or fs_used_gb < 0 or planned_reclaim_gb < 0:
        raise ValueError("Sizes must be non-negative and vhdx_allocated_gb > 0")

    projected_used = max(0.0, fs_used_gb - planned_reclaim_gb)
    current_bloat = max(0.0, vhdx_allocated_gb - fs_used_gb)
    projected_reclaim = max(0.0, vhdx_allocated_gb - projected_used)
    compact_pct = round((projected_reclaim / vhdx_allocated_gb) * 100.0, 1)
    worth_compacting = projected_reclaim >= min_compact_trigger_gb

    return {
        "vhdx_allocated_gb": round(vhdx_allocated_gb, 2),
        "fs_used_gb": round(fs_used_gb, 2),
        "projected_used_gb": round(projected_used, 2),
        "current_bloat_gb": round(current_bloat, 2),
        "projected_compact_reclaim_gb": round(projected_reclaim, 2),
        "reclaim_pct": compact_pct,
        "worth_compacting": worth_compacting,
        "recommendation": (
            "Schedule offline sparse compaction after running the dry-run cleanup."
            if worth_compacting
            else "Allocated bloat is modest; defer compaction until reclaimable >= trigger."
        ),
    }


def build_cleanup_plan(
    directories: list[dict[str, Any]],
    target_reclaim_gb: float = 0.0,
    include_review_tier: bool = True,
) -> dict[str, Any]:
    """Produce a dry-run cleanup plan prioritizing safe caches before review items."""
    classified = classify_disk_usage(directories)
    tier_order = {"safe": 0, "review": 1}
    candidates = [
        item
        for item in classified["items"]
        if item["safety"] == "safe" or (include_review_tier and item["safety"] == "review")
    ]
    candidates.sort(key=lambda x: (tier_order[x["safety"]], -x["size_gb"], x["path"]))

    selected: list[dict[str, Any]] = []
    reclaimed = 0.0
    for item in candidates:
        if target_reclaim_gb > 0 and reclaimed >= target_reclaim_gb:
            break
        selected.append({
            "action": "dry_run_prune",
            "path": item["path"],
            "size_gb": item["size_gb"],
            "category": item["category"],
            "safety": item["safety"],
        })
        reclaimed += item["size_gb"]

    goal_met = True if target_reclaim_gb <= 0 else reclaimed >= target_reclaim_gb
    return {
        "dry_run": True,
        "target_reclaim_gb": round(target_reclaim_gb, 3),
        "planned_reclaim_gb": round(reclaimed, 3),
        "goal_met": goal_met,
        "step_count": len(selected),
        "steps": selected,
    }


def check_disk_budget(
    used_gb: float,
    quota_gb: float,
    monthly_growth_gb: float = 0.0,
    months: int = 6,
) -> dict[str, Any]:
    """Evaluate current and projected WSL disk usage against a quota."""
    if used_gb < 0 or quota_gb <= 0 or months < 0:
        raise ValueError("used_gb >= 0, quota_gb > 0, and months >= 0 required")

    projected_gb = max(0.0, used_gb + monthly_growth_gb * months)
    cur_pct = round((used_gb / quota_gb) * 100.0, 2)
    proj_pct = round((projected_gb / quota_gb) * 100.0, 2)

    months_to_full: float | None = None
    if monthly_growth_gb > 0 and used_gb < quota_gb:
        months_to_full = round((quota_gb - used_gb) / monthly_growth_gb, 1)

    if used_gb >= quota_gb:
        status = "over_quota"
    elif projected_gb > quota_gb:
        status = "breach_projected"
    elif cur_pct >= 80.0 or proj_pct >= 85.0:
        status = "warning"
    else:
        status = "healthy"

    return {
        "used_gb": round(used_gb, 2),
        "quota_gb": round(quota_gb, 2),
        "current_utilization_pct": cur_pct,
        "projected_gb": round(projected_gb, 2),
        "projected_utilization_pct": proj_pct,
        "months_to_full": months_to_full,
        "status": status,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the WSL disk budget planner."""
    args = arguments or {}
    if name == "classify_disk_usage":
        return classify_disk_usage(directories=args["directories"])
    if name == "estimate_vhdx_compaction":
        return estimate_vhdx_compaction(
            vhdx_allocated_gb=float(args["vhdx_allocated_gb"]),
            fs_used_gb=float(args["fs_used_gb"]),
            planned_reclaim_gb=float(args.get("planned_reclaim_gb", 0.0)),
            min_compact_trigger_gb=float(args.get("min_compact_trigger_gb", 5.0)),
        )
    if name == "build_cleanup_plan":
        return build_cleanup_plan(
            directories=args["directories"],
            target_reclaim_gb=float(args.get("target_reclaim_gb", 0.0)),
            include_review_tier=bool(args.get("include_review_tier", True)),
        )
    if name == "check_disk_budget":
        return check_disk_budget(
            used_gb=float(args["used_gb"]),
            quota_gb=float(args["quota_gb"]),
            monthly_growth_gb=float(args.get("monthly_growth_gb", 0.0)),
            months=int(args.get("months", 6)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WSL Virtual-Disk & Cache Cleanup Planner")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
