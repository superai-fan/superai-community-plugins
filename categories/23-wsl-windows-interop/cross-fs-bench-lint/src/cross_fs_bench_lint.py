#!/usr/bin/env python3
"""Cross-FS I/O & Symlink Compatibility Linter (pure Python 3.12 stdlib).

Offline auditor for /mnt I/O hotspots, case-insensitive name collisions,
Windows reserved device names, MAX_PATH limits, and symlink compatibility.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-fs-bench-lint"

BS = chr(92)
COLON = chr(58)

WINDOWS_RESERVED_BASES = frozenset({
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})

ILLEGAL_WIN_CHARS = frozenset('<>:"|?*')
HOT_DIR_NAMES = frozenset({
    "node_modules",
    ".git",
    "target",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "vendor",
    ".cargo",
    ".gradle",
    ".next",
})
HOT_DB_EXTENSIONS = frozenset({".sqlite", ".sqlite3", ".db", ".wal", ".shm", ".mdb"})

MNT_DRIVE_RE = re.compile(r"^/mnt/([A-Za-z])(?:/(.*))?$")
WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):(?:/(.*))?$")

DEFAULT_MAX_PATH = 260
DEFAULT_WARN_PATH = 240
DEFAULT_MAX_COMPONENT = 255

TIER_PENALTIES: dict[str, float] = {
    "native_ext4": 1.0,
    "temp_fs": 0.9,
    "wsl_mnt_drvfs": 8.0,
    "network_unc": 15.0,
    "unknown": 2.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_paths",
        "description": (
            "Audit paths for /mnt I/O hotspots, case-insensitive collisions, Windows "
            "reserved device names, illegal characters, trailing dots/spaces, and MAX_PATH."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "max_path": {"type": "integer", "default": DEFAULT_MAX_PATH},
                "warn_path": {"type": "integer", "default": DEFAULT_WARN_PATH},
                "base_prefix_len": {"type": "integer", "default": 0},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "score_io_hotspots",
        "description": (
            "Classify paths by filesystem tier and compute estimated I/O penalty "
            "multipliers, hot-directory density, and migration priorities."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "workload": {
                    "type": "string",
                    "enum": ["build", "git", "watch", "mixed"],
                    "default": "mixed",
                },
            },
            "required": ["paths"],
        },
    },
    {
        "name": "audit_symlinks",
        "description": (
            "Audit symlink records for absolute POSIX links, cross-boundary links "
            "between native FS and /mnt, root escapes, cycles, and broken targets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "symlinks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "target": {"type": "string"},
                        },
                        "required": ["path", "target"],
                    },
                },
                "workspace_root": {"type": "string", "default": "/srv/projects"},
                "existing_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["symlinks"],
        },
    },
    {
        "name": "suggest_rename_fixes",
        "description": (
            "Generate deterministic, collision-free rename suggestions for reserved "
            "names, illegal chars, trailing dots/spaces, and case collisions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["paths"],
        },
    },
]


def _normalize_slash(path: str) -> str:
    return path.replace(BS, "/").strip()


def _split_components(norm_path: str) -> list[str]:
    stripped = norm_path
    match = WIN_DRIVE_RE.match(stripped)
    if match:
        stripped = match.group(2) or ""
    return [part for part in stripped.split("/") if part]


def _classify_fs_tier(norm_path: str) -> str:
    if norm_path.startswith("//"):
        return "network_unc"
    if MNT_DRIVE_RE.match(norm_path) or WIN_DRIVE_RE.match(norm_path):
        return "wsl_mnt_drvfs"
    if norm_path.startswith("/tmp/") or norm_path == "/tmp" or norm_path.startswith("/dev/shm"):
        return "temp_fs"
    if norm_path.startswith("/"):
        return "native_ext4"
    return "unknown"


def _is_reserved_win_name(component: str) -> bool:
    stripped = component.rstrip(" .")
    if not stripped:
        return False
    base = stripped.split(".", 1)[0].upper()
    return base in WINDOWS_RESERVED_BASES


def _find_illegal_chars(component: str) -> list[str]:
    bad: list[str] = []
    for ch in component:
        if ch in ILLEGAL_WIN_CHARS or ord(ch) < 32:
            label = f"0x{ord(ch):02x}" if ord(ch) < 32 else ch
            if label not in bad:
                bad.append(label)
    return bad


def _is_hot_path(components: list[str]) -> tuple[bool, str | None]:
    for part in components:
        lower = part.lower()
        if lower in HOT_DIR_NAMES:
            return True, f"hot_dir:{lower}"
    if components:
        leaf = components[-1].lower()
        for ext in HOT_DB_EXTENSIONS:
            if leaf.endswith(ext):
                return True, f"hot_db:{ext}"
    return False, None


def _compute_score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 15, "warning": 6, "info": 2}
    return max(0, 100 - sum(weights.get(item["severity"], 0) for item in findings))


def audit_paths(
    paths: list[str],
    max_path: int = DEFAULT_MAX_PATH,
    warn_path: int = DEFAULT_WARN_PATH,
    base_prefix_len: int = 0,
) -> dict[str, Any]:
    """Audit a collection of paths for cross-FS, naming, and length issues."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")
    if max_path < 1 or warn_path < 0 or base_prefix_len < 0:
        raise ValueError("Path length limits must be non-negative")

    findings: list[dict[str, Any]] = []
    siblings_by_parent: dict[str, dict[str, list[str]]] = {}
    mnt_hotspots: list[str] = []
    reserved_hits: list[str] = []
    max_path_hits: list[str] = []

    for raw in paths:
        norm = _normalize_slash(str(raw))
        if not norm:
            continue

        tier = _classify_fs_tier(norm)
        parts = _split_components(norm)
        is_hot, hot_reason = _is_hot_path(parts)

        effective_len = len(norm) + base_prefix_len
        if effective_len > max_path:
            max_path_hits.append(norm)
            findings.append({
                "code": "MAX_PATH_EXCEEDED",
                "severity": "error",
                "path": norm,
                "message": f"Effective path length {effective_len} exceeds {max_path}.",
            })
        elif effective_len > warn_path:
            findings.append({
                "code": "MAX_PATH_WARNING",
                "severity": "warning",
                "path": norm,
                "message": f"Effective path length {effective_len} approaches limit {max_path}.",
            })

        if tier == "wsl_mnt_drvfs":
            if is_hot:
                mnt_hotspots.append(norm)
                findings.append({
                    "code": "MNT_IO_HOTSPOT",
                    "severity": "warning",
                    "path": norm,
                    "message": f"Cross-FS /mnt hotspot ({hot_reason}) suffers high metadata latency.",
                })
            else:
                findings.append({
                    "code": "MNT_PATH_ACCESS",
                    "severity": "info",
                    "path": norm,
                    "message": "Path resides on DrvFs (/mnt or Windows drive mount).",
                })

        for part in parts:
            if len(part) > DEFAULT_MAX_COMPONENT:
                findings.append({
                    "code": "COMPONENT_TOO_LONG",
                    "severity": "error",
                    "path": norm,
                    "message": f"Component {part[:24]}... exceeds {DEFAULT_MAX_COMPONENT} chars.",
                })

            if _is_reserved_win_name(part):
                reserved_hits.append(norm)
                findings.append({
                    "code": "WINDOWS_RESERVED_NAME",
                    "severity": "error",
                    "path": norm,
                    "message": f"Component {part!r} uses a Windows reserved device name.",
                })

            bad_chars = _find_illegal_chars(part)
            if bad_chars:
                findings.append({
                    "code": "ILLEGAL_WINDOWS_CHAR",
                    "severity": "error",
                    "path": norm,
                    "message": f"Component {part!r} contains illegal Windows chars: {bad_chars}.",
                })

            if part.endswith(" ") or part.endswith("."):
                findings.append({
                    "code": "TRAILING_DOT_OR_SPACE",
                    "severity": "error",
                    "path": norm,
                    "message": f"Component {part!r} ends with a dot or space.",
                })

        parent = posixpath.dirname(norm) or "."
        leaf = posixpath.basename(norm)
        if leaf:
            parent_key = parent.lower()
            bucket = siblings_by_parent.setdefault(parent_key, {})
            entries = bucket.setdefault(leaf.lower(), [])
            if leaf not in entries:
                entries.append(leaf)

    case_collisions: list[dict[str, Any]] = []
    for parent_key in sorted(siblings_by_parent):
        for leaf_key, names in sorted(siblings_by_parent[parent_key].items()):
            if len(names) > 1:
                record = {
                    "parent": parent_key,
                    "folded_name": leaf_key,
                    "variants": sorted(names),
                }
                case_collisions.append(record)
                findings.append({
                    "code": "CASE_COLLISION",
                    "severity": "error",
                    "path": f"{parent_key}/{leaf_key}",
                    "message": f"Case-insensitive collision in {parent_key}: {sorted(names)}.",
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "total_paths": len(paths),
        "mnt_hotspot_count": len(mnt_hotspots),
        "case_collision_count": len(case_collisions),
        "case_collisions": case_collisions,
        "reserved_name_count": len(reserved_hits),
        "max_path_violation_count": len(max_path_hits),
        "findings": findings,
        "severity_counts": severity_counts,
        "compatibility_score": _compute_score(findings),
    }


def score_io_hotspots(paths: list[str], workload: str = "mixed") -> dict[str, Any]:
    """Estimate cross-FS I/O penalty multipliers across filesystem tiers."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")
    if workload not in ("build", "git", "watch", "mixed"):
        raise ValueError(f"Unsupported workload: {workload}")

    workload_factor = {
        "build": 1.3,
        "git": 1.5,
        "watch": 1.6,
        "mixed": 1.0,
    }[workload]

    tier_counts: dict[str, int] = {}
    hot_dir_counts: dict[str, int] = {}
    total_penalty = 0.0
    hot_on_mnt = 0

    for raw in paths:
        norm = _normalize_slash(str(raw))
        if not norm:
            continue
        tier = _classify_fs_tier(norm)
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        base = TIER_PENALTIES[tier]
        parts = _split_components(norm)
        is_hot, reason = _is_hot_path(parts)
        if is_hot and reason:
            hot_dir_counts[reason] = hot_dir_counts.get(reason, 0) + 1
            base *= 1.8 if tier in ("wsl_mnt_drvfs", "network_unc") else 1.1
            if tier in ("wsl_mnt_drvfs", "network_unc"):
                hot_on_mnt += 1
        total_penalty += base * workload_factor

    count = sum(tier_counts.values())
    avg_multiplier = round(total_penalty / count, 2) if count else 1.0
    if hot_on_mnt > 0 or tier_counts.get("network_unc", 0) > 0:
        priority = "high"
        recommendation = "Relocate active repositories and dependency folders onto native ext4."
    elif tier_counts.get("wsl_mnt_drvfs", 0) > 0:
        priority = "medium"
        recommendation = "Keep large build artifacts and git caches on native ext4."
    else:
        priority = "low"
        recommendation = "Filesystem layout is already optimal for WSL workloads."

    return {
        "workload": workload,
        "total_paths": count,
        "tier_counts": tier_counts,
        "hot_dir_counts": hot_dir_counts,
        "hot_paths_on_cross_fs": hot_on_mnt,
        "avg_io_penalty_multiplier": avg_multiplier,
        "migration_priority": priority,
        "recommendation": recommendation,
    }


def _resolve_symlink_target(link_path: str, target: str) -> str:
    norm_target = _normalize_slash(target)
    if norm_target.startswith("/") or WIN_DRIVE_RE.match(norm_target):
        return posixpath.normpath(norm_target)
    parent = posixpath.dirname(_normalize_slash(link_path))
    return posixpath.normpath(posixpath.join(parent, norm_target))


def audit_symlinks(
    symlinks: list[dict[str, str]],
    workspace_root: str = "/srv/projects",
    existing_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Inspect symlink records for boundary crossings, escapes, cycles, and breakage."""
    if not isinstance(symlinks, list):
        raise ValueError("symlinks must be a list of objects")

    root = posixpath.normpath(_normalize_slash(workspace_root))
    known = (
        {posixpath.normpath(_normalize_slash(p)) for p in existing_paths}
        if existing_paths is not None
        else None
    )

    findings: list[dict[str, Any]] = []
    graph: dict[str, str] = {}

    for item in symlinks:
        if not isinstance(item, dict) or "path" not in item or "target" not in item:
            raise ValueError("Each symlink entry requires 'path' and 'target'")
        link_path = posixpath.normpath(_normalize_slash(str(item["path"])))
        raw_target = _normalize_slash(str(item["target"]))
        resolved = _resolve_symlink_target(link_path, raw_target)
        graph[link_path] = resolved

        if link_path == resolved:
            findings.append({
                "code": "SYMLINK_SELF_LOOP",
                "severity": "error",
                "path": link_path,
                "target": raw_target,
                "message": "Symlink points directly to itself.",
            })
            continue

        link_tier = _classify_fs_tier(link_path)
        target_tier = _classify_fs_tier(resolved)
        if link_tier != target_tier and "unknown" not in (link_tier, target_tier):
            findings.append({
                "code": "CROSS_BOUNDARY_SYMLINK",
                "severity": "warning",
                "path": link_path,
                "target": raw_target,
                "message": f"Symlink crosses filesystem boundary ({link_tier} -> {target_tier}).",
            })

        if raw_target.startswith("/") and target_tier == "native_ext4":
            findings.append({
                "code": "ABSOLUTE_POSIX_SYMLINK",
                "severity": "warning",
                "path": link_path,
                "target": raw_target,
                "message": "Absolute POSIX symlink target cannot be followed natively by Windows tools.",
            })

        if not raw_target.startswith("/") and not WIN_DRIVE_RE.match(raw_target):
            if not (resolved == root or resolved.startswith(root.rstrip("/") + "/")):
                findings.append({
                    "code": "SYMLINK_ESCAPES_ROOT",
                    "severity": "error",
                    "path": link_path,
                    "target": raw_target,
                    "message": f"Relative symlink resolves outside workspace_root ({root}).",
                })

        if known is not None and resolved not in known and resolved not in graph:
            findings.append({
                "code": "BROKEN_SYMLINK_TARGET",
                "severity": "error",
                "path": link_path,
                "target": raw_target,
                "message": f"Resolved target {resolved} not found in existing_paths inventory.",
            })

    reported_cycles: set[tuple[str, ...]] = set()
    for start in sorted(graph):
        visited: list[str] = []
        current = start
        while current in graph:
            if current in visited:
                cycle_start = visited.index(current)
                cycle = tuple(sorted(visited[cycle_start:]))
                if len(cycle) > 1 and cycle not in reported_cycles:
                    reported_cycles.add(cycle)
                    findings.append({
                        "code": "SYMLINK_CYCLE",
                        "severity": "error",
                        "path": start,
                        "target": graph[start],
                        "message": f"Multi-hop symlink cycle detected: {' -> '.join(cycle)}.",
                    })
                break
            visited.append(current)
            current = graph[current]

    return {
        "total_symlinks": len(symlinks),
        "finding_count": len(findings),
        "cycle_count": len(reported_cycles),
        "findings": findings,
        "compatibility_score": _compute_score(findings),
    }


def _sanitize_component(name: str) -> str:
    cleaned = "".join("_" if (ch in ILLEGAL_WIN_CHARS or ord(ch) < 32) else ch for ch in name)
    cleaned = cleaned.rstrip(" .")
    if not cleaned:
        cleaned = "renamed_item"
    if _is_reserved_win_name(cleaned):
        cleaned = f"_{cleaned}"
    return cleaned


def suggest_rename_fixes(paths: list[str]) -> dict[str, Any]:
    """Produce deterministic, collision-free rename plans for incompatible paths."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")

    suggestions: list[dict[str, Any]] = []
    reserved_by_parent: dict[str, set[str]] = {}

    for raw in paths:
        norm = _normalize_slash(str(raw))
        if not norm:
            continue
        parent = posixpath.dirname(norm) or "."
        leaf = posixpath.basename(norm)
        parent_key = parent.lower()
        used = reserved_by_parent.setdefault(parent_key, set())

        candidate = _sanitize_component(leaf)
        reasons: list[str] = []
        if _is_reserved_win_name(leaf):
            reasons.append("reserved_device_name")
        if _find_illegal_chars(leaf):
            reasons.append("illegal_windows_char")
        if leaf.endswith(" ") or leaf.endswith("."):
            reasons.append("trailing_dot_or_space")

        folded = candidate.lower()
        if folded in used:
            reasons.append("case_collision")
            stem, dot, ext = candidate.partition(".")
            counter = 1
            while True:
                trial = f"{stem}_{counter}{dot}{ext}" if dot else f"{stem}_{counter}"
                if trial.lower() not in used:
                    candidate = trial
                    folded = candidate.lower()
                    break
                counter += 1

        used.add(folded)
        if candidate != leaf:
            new_path = posixpath.join(parent, candidate) if parent != "." else candidate
            suggestions.append({
                "original_path": norm,
                "suggested_path": new_path,
                "original_name": leaf,
                "suggested_name": candidate,
                "reasons": reasons,
            })

    return {
        "total_paths": len(paths),
        "rename_count": len(suggestions),
        "suggestions": suggestions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cross-FS linter implementation."""
    args = arguments or {}
    if name == "audit_paths":
        return audit_paths(
            paths=args["paths"],
            max_path=int(args.get("max_path", DEFAULT_MAX_PATH)),
            warn_path=int(args.get("warn_path", DEFAULT_WARN_PATH)),
            base_prefix_len=int(args.get("base_prefix_len", 0)),
        )
    if name == "score_io_hotspots":
        return score_io_hotspots(
            paths=args["paths"],
            workload=args.get("workload", "mixed"),
        )
    if name == "audit_symlinks":
        return audit_symlinks(
            symlinks=args["symlinks"],
            workspace_root=args.get("workspace_root", "/srv/projects"),
            existing_paths=args.get("existing_paths"),
        )
    if name == "suggest_rename_fixes":
        return suggest_rename_fixes(paths=args["paths"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-FS I/O & Symlink Compatibility Linter")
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
