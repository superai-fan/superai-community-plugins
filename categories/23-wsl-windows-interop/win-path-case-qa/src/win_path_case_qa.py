#!/usr/bin/env python3
"""Case-Insensitive Collision & Git Path QA (pure Python 3.12 stdlib).

Offline auditor for Git repository paths detecting case-folding collisions,
dir/file clashes, Windows reserved names, illegal chars, and MAX_PATH limits.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import sys
from typing import Any

PLUGIN_ID = "superai-win-path-case-qa"

BS = chr(92)
WINDOWS_RESERVED = frozenset({
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
ILLEGAL_CHARS = frozenset('<>:"|?*')
DEFAULT_MAX_PATH = 260

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_repo_paths",
        "description": (
            "Audit repository paths for case-insensitive file/dir collisions, "
            "file-vs-directory clashes, Windows reserved names, illegal chars, "
            "trailing dots/spaces, and MAX_PATH checkout risks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "max_path": {"type": "integer", "default": DEFAULT_MAX_PATH},
                "prefix_len": {"type": "integer", "default": 0},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "find_case_collisions",
        "description": (
            "Detect file-level and parent-directory-level case-folding collisions "
            "across a repository path inventory."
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
    {
        "name": "suggest_git_renames",
        "description": (
            "Generate deterministic collision-free rename plans for paths that "
            "collide under case-folding or violate Windows naming rules."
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
    {
        "name": "check_checkout_limits",
        "description": (
            "Check repository path lengths against a simulated checkout prefix "
            "length and MAX_PATH ceiling."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "prefix_len": {"type": "integer", "default": 0},
                "max_path": {"type": "integer", "default": DEFAULT_MAX_PATH},
            },
            "required": ["paths"],
        },
    },
]


def _norm(raw: str) -> str:
    return raw.replace(BS, "/").strip().strip("/")


def _is_reserved(part: str) -> bool:
    stripped = part.rstrip(" .")
    if not stripped:
        return False
    return stripped.split(".", 1)[0].upper() in WINDOWS_RESERVED


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def find_case_collisions(paths: list[str]) -> dict[str, Any]:
    """Detect file-level and directory-level case-insensitive collisions."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")

    file_groups: dict[str, set[str]] = {}
    dir_groups: dict[str, set[str]] = {}

    for raw in paths:
        norm = _norm(str(raw))
        if not norm:
            continue
        file_groups.setdefault(norm.lower(), set()).add(norm)
        parts = norm.split("/")
        for depth in range(1, len(parts)):
            dir_prefix = "/".join(parts[:depth])
            dir_groups.setdefault(dir_prefix.lower(), set()).add(dir_prefix)

    file_collisions = [
        {"folded": k, "variants": sorted(v)}
        for k, v in sorted(file_groups.items())
        if len(v) > 1
    ]
    dir_collisions = [
        {"folded": k, "variants": sorted(v)}
        for k, v in sorted(dir_groups.items())
        if len(v) > 1
    ]

    return {
        "path_count": len(paths),
        "file_collision_count": len(file_collisions),
        "dir_collision_count": len(dir_collisions),
        "clean": not (file_collisions or dir_collisions),
        "file_collisions": file_collisions,
        "dir_collisions": dir_collisions,
    }


def check_checkout_limits(
    paths: list[str],
    prefix_len: int = 0,
    max_path: int = DEFAULT_MAX_PATH,
) -> dict[str, Any]:
    """Check whether paths exceed max_path when mounted under prefix_len."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")
    if prefix_len < 0 or max_path < 1:
        raise ValueError("prefix_len must be >= 0 and max_path >= 1")

    violations: list[dict[str, Any]] = []
    max_observed = 0
    for raw in paths:
        norm = _norm(str(raw))
        eff_len = len(norm) + prefix_len
        if eff_len > max_observed:
            max_observed = eff_len
        if eff_len > max_path:
            violations.append({
                "path": norm,
                "effective_length": eff_len,
                "overflow_chars": eff_len - max_path,
            })

    return {
        "prefix_len": prefix_len,
        "max_path": max_path,
        "max_observed_length": max_observed,
        "violation_count": len(violations),
        "safe": len(violations) == 0,
        "violations": violations,
    }


def audit_repo_paths(
    paths: list[str],
    max_path: int = DEFAULT_MAX_PATH,
    prefix_len: int = 0,
) -> dict[str, Any]:
    """Run full cross-OS checkout compatibility audit across repo paths."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")

    findings: list[dict[str, Any]] = []
    dir_set: set[str] = set()
    file_set: set[str] = set()

    for raw in paths:
        norm = _norm(str(raw))
        if not norm:
            continue
        file_set.add(norm.lower())
        parts = norm.split("/")
        for depth in range(1, len(parts)):
            dir_set.add("/".join(parts[:depth]).lower())

        for part in parts:
            if _is_reserved(part):
                findings.append({
                    "code": "WINDOWS_RESERVED_NAME",
                    "severity": "error",
                    "path": norm,
                    "message": f"Segment {part!r} uses a Windows reserved device name.",
                })
            if any((ch in ILLEGAL_CHARS or ord(ch) < 32) for ch in part):
                findings.append({
                    "code": "ILLEGAL_WINDOWS_CHAR",
                    "severity": "error",
                    "path": norm,
                    "message": f"Segment {part!r} contains characters forbidden on Windows.",
                })
            if part.endswith(" ") or part.endswith("."):
                findings.append({
                    "code": "TRAILING_DOT_OR_SPACE",
                    "severity": "error",
                    "path": norm,
                    "message": f"Segment {part!r} ends with a dot or space.",
                })

    for clash in sorted(file_set & dir_set):
        findings.append({
            "code": "FILE_DIR_CLASH",
            "severity": "error",
            "path": clash,
            "message": f"Path {clash!r} appears as both a file and a directory.",
        })

    case_res = find_case_collisions(paths)
    for item in case_res["file_collisions"]:
        findings.append({
            "code": "FILE_CASE_COLLISION",
            "severity": "error",
            "path": item["folded"],
            "message": f"Case-insensitive file collision: {item['variants']}.",
        })
    for item in case_res["dir_collisions"]:
        findings.append({
            "code": "DIR_CASE_COLLISION",
            "severity": "error",
            "path": item["folded"],
            "message": f"Case-insensitive directory collision: {item['variants']}.",
        })

    len_res = check_checkout_limits(paths, prefix_len=prefix_len, max_path=max_path)
    for viol in len_res["violations"]:
        findings.append({
            "code": "MAX_PATH_EXCEEDED",
            "severity": "error",
            "path": viol["path"],
            "message": f"Effective length {viol['effective_length']} exceeds {max_path}.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "path_count": len(paths),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "compatibility_score": _score(findings),
    }


def suggest_git_renames(paths: list[str]) -> dict[str, Any]:
    """Generate deterministic collision-free rename suggestions."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")

    used_folded: set[str] = set()
    renames: list[dict[str, Any]] = []

    for raw in paths:
        norm = _norm(str(raw))
        if not norm:
            continue
        parts = norm.split("/")
        reasons: list[str] = []
        clean_parts: list[str] = []
        for part in parts:
            cleaned = "".join("_" if (ch in ILLEGAL_CHARS or ord(ch) < 32) else ch for ch in part)
            if cleaned != part:
                reasons.append("illegal_char")
            trimmed = cleaned.rstrip(" .") or "item"
            if trimmed != cleaned:
                reasons.append("trailing_dot_or_space")
            cleaned = trimmed
            if _is_reserved(cleaned):
                cleaned = f"_{cleaned}"
                reasons.append("reserved_name")
            clean_parts.append(cleaned)

        candidate = posixpath.join(*clean_parts)
        folded = candidate.lower()
        if folded in used_folded:
            reasons.append("case_collision")
            parent = posixpath.dirname(candidate)
            leaf = posixpath.basename(candidate)
            stem, dot, ext = leaf.partition(".")
            n = 1
            while True:
                trial_leaf = f"{stem}_{n}{dot}{ext}" if dot else f"{stem}_{n}"
                trial = posixpath.join(parent, trial_leaf) if parent else trial_leaf
                if trial.lower() not in used_folded:
                    candidate = trial
                    folded = candidate.lower()
                    break
                n += 1

        used_folded.add(folded)
        if candidate != norm:
            renames.append({
                "source": norm,
                "target": candidate,
                "reasons": list(dict.fromkeys(reasons)),
            })

    return {
        "total_paths": len(paths),
        "rename_count": len(renames),
        "renames": renames,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the Git case-collision QA tool."""
    args = arguments or {}
    if name == "audit_repo_paths":
        return audit_repo_paths(
            paths=args["paths"],
            max_path=int(args.get("max_path", DEFAULT_MAX_PATH)),
            prefix_len=int(args.get("prefix_len", 0)),
        )
    if name == "find_case_collisions":
        return find_case_collisions(paths=args["paths"])
    if name == "suggest_git_renames":
        return suggest_git_renames(paths=args["paths"])
    if name == "check_checkout_limits":
        return check_checkout_limits(
            paths=args["paths"],
            prefix_len=int(args.get("prefix_len", 0)),
            max_path=int(args.get("max_path", DEFAULT_MAX_PATH)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Case-Insensitive Collision & Git Path QA")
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
