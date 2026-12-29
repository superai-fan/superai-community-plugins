#!/usr/bin/env python3
"""Cross-OS Relative & Monorepo Path Linter (pure Python 3.12 stdlib).

Offline auditor and normalizer for monorepo config path fields checking
absolute-path leaks, mixed separators, redundant segments, and root escapes.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-normalize"

BS = chr(92)
DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z][:]")
MNT_PREFIX_RE = re.compile(r"^/mnt/[A-Za-z](?:/|$)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_config_paths",
        "description": (
            "Audit config key-to-path mappings for absolute-path leaks, drive "
            "prefixes, mixed separators, redundant '.'/'..', and duplicate slashes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
                "allow_absolute": {"type": "boolean", "default": False},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "normalize_relative_path",
        "description": (
            "Normalize a path to canonical forward-slash form, optionally rebasing "
            "under repo_root when an absolute path is supplied."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "repo_root": {"type": "string", "default": ""},
            },
            "required": ["path"],
        },
    },
    {
        "name": "check_monorepo_boundaries",
        "description": (
            "Check whether relative path references from a package directory "
            "escape the package or monorepo root."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "package_dir": {"type": "string"},
                "refs": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["package_dir", "refs"],
        },
    },
    {
        "name": "batch_normalize_paths",
        "description": (
            "Normalize a list of paths and return before/after mappings with "
            "aggregate rewrite counts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "repo_root": {"type": "string", "default": ""},
            },
            "required": ["paths"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_config_paths(
    paths: dict[str, str],
    allow_absolute: bool = False,
) -> dict[str, Any]:
    """Audit config path values for portability and normalization hazards."""
    if not isinstance(paths, dict):
        raise ValueError("paths must be an object mapping key to path string")

    findings: list[dict[str, Any]] = []
    for key, raw in sorted(paths.items()):
        val = str(raw).strip()
        if not val:
            findings.append({
                "code": "EMPTY_PATH",
                "severity": "warning",
                "key": key,
                "path": raw,
                "message": f"Config field {key!r} has an empty path.",
            })
            continue

        has_bs = BS in val
        has_fs = "/" in val
        if has_bs and has_fs:
            findings.append({
                "code": "MIXED_SEPARATORS",
                "severity": "error",
                "key": key,
                "path": val,
                "message": f"Field {key!r} mixes forward slashes and backslashes.",
            })
        elif has_bs:
            findings.append({
                "code": "BACKSLASH_SEPARATOR",
                "severity": "warning",
                "key": key,
                "path": val,
                "message": f"Field {key!r} uses backslashes; prefer forward slashes.",
            })

        slash = val.replace(BS, "/")
        if DRIVE_PREFIX_RE.match(slash):
            findings.append({
                "code": "NON_PORTABLE_DRIVE_PREFIX",
                "severity": "error",
                "key": key,
                "path": val,
                "message": f"Field {key!r} leaks a machine-specific drive prefix.",
            })
        elif MNT_PREFIX_RE.match(slash):
            findings.append({
                "code": "NON_PORTABLE_MNT_PREFIX",
                "severity": "error",
                "key": key,
                "path": val,
                "message": f"Field {key!r} leaks a WSL /mnt path.",
            })
        elif slash.startswith("/") and not allow_absolute:
            findings.append({
                "code": "ABSOLUTE_PATH_LEAK",
                "severity": "error",
                "key": key,
                "path": val,
                "message": f"Field {key!r} uses an absolute path instead of a relative path.",
            })

        if "//" in slash and not slash.startswith("//"):
            findings.append({
                "code": "DUPLICATE_SLASH",
                "severity": "info",
                "key": key,
                "path": val,
                "message": f"Field {key!r} contains consecutive slashes.",
            })

        segments = [s for s in slash.split("/") if s]
        if "." in segments or ".." in segments:
            findings.append({
                "code": "REDUNDANT_OR_PARENT_SEGMENT",
                "severity": "warning",
                "key": key,
                "path": val,
                "message": f"Field {key!r} contains unnormalized '.' or '..' segments.",
            })

        if len(slash) > 1 and slash.endswith("/"):
            findings.append({
                "code": "TRAILING_SEPARATOR",
                "severity": "info",
                "key": key,
                "path": val,
                "message": f"Field {key!r} ends with a trailing separator.",
            })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "field_count": len(paths),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def normalize_relative_path(
    path: str,
    repo_root: str = "",
) -> dict[str, Any]:
    """Normalize a single path to canonical forward-slash relative form."""
    if not isinstance(path, str):
        raise ValueError("path must be a string")

    slash = path.replace(BS, "/").strip()
    actions: list[str] = []
    if BS in path:
        actions.append("backslashes_replaced")

    root = repo_root.replace(BS, "/").strip().rstrip("/")
    if root and slash.startswith(root + "/"):
        slash = slash[len(root) + 1:]
        actions.append("rebased_to_repo_root")
    elif root and slash == root:
        slash = "."
        actions.append("rebased_to_repo_root")

    if "//" in slash:
        slash = re.sub(r"/+", "/", slash)
        actions.append("collapsed_slashes")

    norm = posixpath.normpath(slash) if slash else "."
    if norm != slash:
        actions.append("collapsed_segments")

    return {
        "original": path,
        "normalized": norm,
        "changed": norm != path,
        "is_relative": not (norm.startswith("/") or bool(DRIVE_PREFIX_RE.match(norm))),
        "actions": list(dict.fromkeys(actions)),
    }


def check_monorepo_boundaries(
    package_dir: str,
    refs: list[str],
) -> dict[str, Any]:
    """Verify relative references do not escape package_dir or repo root."""
    if not isinstance(refs, list):
        raise ValueError("refs must be a list of strings")

    pkg = posixpath.normpath(package_dir.replace(BS, "/").strip().strip("/"))
    if not pkg or pkg == ".":
        raise ValueError("package_dir must be a non-empty relative path")

    escapes_package: list[dict[str, str]] = []
    escapes_repo: list[dict[str, str]] = []

    for raw in refs:
        ref = str(raw).replace(BS, "/").strip()
        if not ref:
            continue
        if ref.startswith("/") or DRIVE_PREFIX_RE.match(ref):
            escapes_repo.append({"ref": ref, "resolved": ref, "reason": "absolute_path"})
            continue
        resolved = posixpath.normpath(posixpath.join(pkg, ref))
        if resolved == ".." or resolved.startswith("../"):
            escapes_repo.append({"ref": ref, "resolved": resolved, "reason": "escapes_repo_root"})
        elif not (resolved == pkg or resolved.startswith(pkg + "/")):
            escapes_package.append({"ref": ref, "resolved": resolved, "reason": "escapes_package_dir"})

    return {
        "package_dir": pkg,
        "ref_count": len(refs),
        "clean": not (escapes_package or escapes_repo),
        "escapes_package": escapes_package,
        "escapes_repo": escapes_repo,
    }


def batch_normalize_paths(
    paths: list[str],
    repo_root: str = "",
) -> dict[str, Any]:
    """Normalize a list of paths and summarize changes."""
    if not isinstance(paths, list):
        raise ValueError("paths must be a list of strings")

    items = [normalize_relative_path(str(p), repo_root=repo_root) for p in paths]
    changed_count = sum(1 for i in items if i["changed"])
    return {
        "total_count": len(items),
        "changed_count": changed_count,
        "items": items,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the monorepo path linter."""
    args = arguments or {}
    if name == "audit_config_paths":
        return audit_config_paths(
            paths=args["paths"],
            allow_absolute=bool(args.get("allow_absolute", False)),
        )
    if name == "normalize_relative_path":
        return normalize_relative_path(
            path=args["path"],
            repo_root=args.get("repo_root", ""),
        )
    if name == "check_monorepo_boundaries":
        return check_monorepo_boundaries(
            package_dir=args["package_dir"],
            refs=args["refs"],
        )
    if name == "batch_normalize_paths":
        return batch_normalize_paths(
            paths=args["paths"],
            repo_root=args.get("repo_root", ""),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Relative & Monorepo Path Linter")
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
