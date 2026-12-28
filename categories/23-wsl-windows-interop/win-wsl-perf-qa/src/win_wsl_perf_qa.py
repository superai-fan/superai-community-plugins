#!/usr/bin/env python3
"""Cross-OS Build & Watcher Bottleneck Audit (pure Python 3.12 stdlib).

Offline analyzer for build/watcher path manifests on WSL flagging /mnt
high-churn dirs, inotify watch exhaustion, speedup gains, and ignore globs.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-perf-qa"

BS = chr(92)
MNT_RE = re.compile(r"^/mnt/[A-Za-z](?:/|$)")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z][:]")

HOT_DIRS: dict[str, str] = {
    "node_modules": "**/node_modules/**",
    ".git": "**/.git/**",
    "target": "**/target/**",
    "dist": "**/dist/**",
    "build": "**/build/**",
    "__pycache__": "**/__pycache__/**",
    ".venv": "**/.venv/**",
    "vendor": "**/vendor/**",
    ".next": "**/.next/**",
    ".gradle": "**/.gradle/**",
}
CHURN_WEIGHT: dict[str, float] = {
    "low": 1.0,
    "medium": 1.8,
    "high": 3.0,
}
DEFAULT_MAX_WATCHES = 65536

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_build_manifest",
        "description": (
            "Audit declarative build/watch directory manifests for /mnt cross-FS "
            "bottlenecks, high file-count hotspots, and churn amplification."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "file_count_warn": {"type": "integer", "default": 5000},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "check_inotify_budget",
        "description": (
            "Estimate total inotify watch demand across entries and check "
            "headroom against max_user_watches."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "max_user_watches": {"type": "integer", "default": DEFAULT_MAX_WATCHES},
                "exclude_hot_dirs": {"type": "boolean", "default": False},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "estimate_migration_speedup",
        "description": (
            "Estimate relative build and watcher speedup when moving cross-FS "
            "/mnt project trees onto native Linux ext4."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "recommend_watcher_ignores",
        "description": (
            "Generate normalized ignore glob patterns covering detected high-churn "
            "dependency, cache, and build output directories."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["entries"],
        },
    },
]


def _norm(path: str) -> str:
    return path.replace(BS, "/").strip()


def _is_cross_fs(path: str) -> bool:
    return bool(MNT_RE.match(path) or WIN_DRIVE_RE.match(path))


def _match_hot_dir(path: str) -> str | None:
    parts = [p.lower() for p in path.split("/") if p]
    for part in parts:
        if part in HOT_DIRS:
            return part
    return None


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 8, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_build_manifest(
    entries: list[dict[str, Any]],
    file_count_warn: int = 5000,
) -> dict[str, Any]:
    """Analyze build/watch manifests for /mnt bottlenecks and high-churn dirs."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")

    findings: list[dict[str, Any]] = []
    cross_fs_files = 0
    total_files = 0

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"Entry at index {idx} must be an object")
        path = _norm(str(entry.get("path", "")))
        fcount = max(0, int(entry.get("file_count", 0)))
        churn = str(entry.get("churn", "medium")).strip().lower()
        total_files += fcount
        cross = _is_cross_fs(path)
        hot = _match_hot_dir(path)

        if cross:
            cross_fs_files += fcount
            if hot or fcount >= file_count_warn:
                findings.append({
                    "code": "MNT_HIGH_CHURN_BOTTLENECK",
                    "severity": "error",
                    "path": path,
                    "file_count": fcount,
                    "hot_dir": hot,
                    "message": (
                        f"Cross-FS path {path!r} ({fcount} files) suffers heavy DrvFs "
                        f"metadata overhead (churn={churn})."
                    ),
                })
            else:
                findings.append({
                    "code": "MNT_BUILD_PATH",
                    "severity": "warning",
                    "path": path,
                    "file_count": fcount,
                    "message": f"Build path {path!r} sits on /mnt cross-FS storage.",
                })
        elif hot and fcount >= file_count_warn:
            findings.append({
                "code": "LARGE_HOT_DIR_WATCHED",
                "severity": "warning",
                "path": path,
                "file_count": fcount,
                "hot_dir": hot,
                "message": f"Exclude high-count {hot!r} ({fcount} files) from file watchers.",
            })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    cross_share = round((cross_fs_files / total_files) * 100.0, 1) if total_files else 0.0
    return {
        "entry_count": len(entries),
        "total_files": total_files,
        "cross_fs_files": cross_fs_files,
        "cross_fs_share_pct": cross_share,
        "severity_counts": severity_counts,
        "findings": findings,
        "perf_score": _score(findings),
    }


def check_inotify_budget(
    entries: list[dict[str, Any]],
    max_user_watches: int = DEFAULT_MAX_WATCHES,
    exclude_hot_dirs: bool = False,
) -> dict[str, Any]:
    """Compare aggregate watched dirs against max_user_watches."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    if max_user_watches < 1:
        raise ValueError("max_user_watches must be >= 1")

    demand = 0
    excluded_watches = 0
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        path = _norm(str(entry.get("path", "")))
        if "dir_count" in entry:
            watches = max(0, int(entry["dir_count"]))
        else:
            watches = max(1, int(entry.get("file_count", 0)) // 8)
        if exclude_hot_dirs and _match_hot_dir(path):
            excluded_watches += watches
            continue
        demand += watches

    util_pct = round((demand / max_user_watches) * 100.0, 1)
    if demand > max_user_watches:
        status = "exhausted"
    elif util_pct >= 80.0:
        status = "tight"
    else:
        status = "healthy"

    return {
        "max_user_watches": max_user_watches,
        "watch_demand": demand,
        "excluded_watches": excluded_watches,
        "headroom": max_user_watches - demand,
        "utilization_pct": util_pct,
        "status": status,
    }


def estimate_migration_speedup(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Estimate build time savings when relocating /mnt entries to native ext4."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")

    current_total = 0.0
    projected_total = 0.0
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        path = _norm(str(entry.get("path", "")))
        churn = str(entry.get("churn", "medium")).strip().lower()
        c_weight = CHURN_WEIGHT.get(churn, 1.5)
        fcount = max(0, int(entry.get("file_count", 0)))
        dur = float(entry.get("build_seconds", max(1.0, fcount / 1000.0)))
        current_total += dur
        if _is_cross_fs(path):
            factor = 4.5 if _match_hot_dir(path) else 2.6
            factor *= 0.8 + (0.2 * c_weight)
            projected_total += dur / factor
        else:
            projected_total += dur

    speedup = round(current_total / projected_total, 2) if projected_total > 0 else 1.0
    saved = round(max(0.0, current_total - projected_total), 2)
    return {
        "current_build_seconds": round(current_total, 2),
        "projected_native_seconds": round(projected_total, 2),
        "estimated_saved_seconds": saved,
        "estimated_speedup_x": speedup,
    }


def recommend_watcher_ignores(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Return deduplicated watcher ignore globs for detected hot directories."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")

    detected: list[str] = []
    globs: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        path = _norm(str(entry.get("path", "")))
        hot = _match_hot_dir(path)
        if hot and hot not in detected:
            detected.append(hot)
            globs.append(HOT_DIRS[hot])

    return {
        "detected_hot_dirs": sorted(detected),
        "ignore_globs": sorted(globs),
        "pattern_count": len(globs),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the WSL perf QA auditor."""
    args = arguments or {}
    if name == "audit_build_manifest":
        return audit_build_manifest(
            entries=args["entries"],
            file_count_warn=int(args.get("file_count_warn", 5000)),
        )
    if name == "check_inotify_budget":
        return check_inotify_budget(
            entries=args["entries"],
            max_user_watches=int(args.get("max_user_watches", DEFAULT_MAX_WATCHES)),
            exclude_hot_dirs=bool(args.get("exclude_hot_dirs", False)),
        )
    if name == "estimate_migration_speedup":
        return estimate_migration_speedup(entries=args["entries"])
    if name == "recommend_watcher_ignores":
        return recommend_watcher_ignores(entries=args["entries"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Build & Watcher Bottleneck Audit")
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
