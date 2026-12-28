"""Repo Relative-Path & Broken-Ref Checker plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-repo-relpath-qa"

BS = chr(92)
WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[/]")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_repo_refs",
        "description": "Validate relative path references against a repo_files tree snapshot for broken refs, case drift, escapes, and backslashes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Repository-relative file paths present in snapshot.",
                },
                "refs": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Reference objects with source and target strings.",
                },
            },
            "required": ["repo_files", "refs"],
        },
    },
    {
        "name": "resolve_relative_ref",
        "description": "Resolve a relative target path from a repo-relative source file and detect root escape.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Source file path inside repository.",
                },
                "target": {
                    "type": "string",
                    "description": "Relative target reference string.",
                },
            },
            "required": ["source", "target"],
        },
    },
    {
        "name": "find_orphan_files",
        "description": "List repository files not targeted by any valid reference (optionally ignoring prefixes).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Repository-relative file paths.",
                },
                "refs": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Reference objects with source and target.",
                },
                "ignore_prefixes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional path prefixes excluded from orphan list.",
                },
            },
            "required": ["repo_files", "refs"],
        },
    },
    {
        "name": "suggest_ref_fixes",
        "description": "Suggest corrected forward-slash exact-case targets for drifted or backslash references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Repository-relative file paths.",
                },
                "refs": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Reference objects with source and target.",
                },
            },
            "required": ["repo_files", "refs"],
        },
    },
]


def _norm_repo_path(raw: str) -> str:
    clean = raw.strip().replace(BS, "/")
    while clean.startswith("./"):
        clean = clean[2:]
    clean = re.sub(r"/+", "/", clean)
    return clean.strip("/")


def _strip_fragment_query(target: str) -> str:
    for sep in ("#", "?"):
        if sep in target:
            target = target.split(sep, 1)[0]
    return target.strip()


def resolve_relative_ref(source: str, target: str) -> dict[str, Any]:
    """Resolve a target path relative to source file within a logical repo root."""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source must be a non-empty string")
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string")

    src_norm = _norm_repo_path(source)
    src_dir = posixpath.dirname(src_norm)
    raw_stripped = _strip_fragment_query(target)
    has_backslash = BS in raw_stripped
    tgt_posix = raw_stripped.replace(BS, "/")

    is_abs = tgt_posix.startswith("/") or bool(WIN_DRIVE_RE.match(tgt_posix))
    if not raw_stripped:
        return {
            "source": src_norm,
            "target": target,
            "resolved": src_norm,
            "escaped_root": False,
            "is_absolute": False,
            "has_backslash": has_backslash,
        }
    if is_abs:
        return {
            "source": src_norm,
            "target": target,
            "resolved": tgt_posix,
            "escaped_root": False,
            "is_absolute": True,
            "has_backslash": has_backslash,
        }

    joined = posixpath.join(src_dir, tgt_posix) if src_dir else tgt_posix
    resolved = posixpath.normpath(joined)
    escaped = resolved == ".." or resolved.startswith("../")
    if resolved == ".":
        resolved = ""
    return {
        "source": src_norm,
        "target": target,
        "resolved": resolved,
        "escaped_root": escaped,
        "is_absolute": False,
        "has_backslash": has_backslash,
    }


def _build_repo_index(repo_files: list[str]) -> tuple[set[str], dict[str, list[str]], set[str]]:
    if not isinstance(repo_files, list) or not all(isinstance(f, str) for f in repo_files):
        raise ValueError("repo_files must be a list of strings")
    exact: set[str] = set()
    lower_map: dict[str, list[str]] = {}
    dirs: set[str] = set()
    for raw in repo_files:
        norm = _norm_repo_path(raw)
        if not norm:
            continue
        exact.add(norm)
        lower_map.setdefault(norm.lower(), []).append(norm)
        parent = posixpath.dirname(norm)
        while parent and parent != ".":
            dirs.add(parent)
            parent = posixpath.dirname(parent)
    for k in lower_map:
        lower_map[k].sort()
    return exact, lower_map, dirs


def _validate_refs(refs: Any) -> list[dict[str, str]]:
    if not isinstance(refs, list):
        raise ValueError("refs must be a list of objects")
    out: list[dict[str, str]] = []
    for idx, item in enumerate(refs):
        if not isinstance(item, dict):
            raise ValueError(f"ref at index {idx} must be an object")
        src = str(item.get("source", "")).strip()
        tgt = str(item.get("target", "")).strip()
        if not src or not tgt:
            raise ValueError(f"ref at index {idx} must include non-empty source and target")
        out.append({"source": src, "target": tgt})
    return out


def audit_repo_refs(
    repo_files: list[str],
    refs: list[dict[str, str]],
) -> dict[str, Any]:
    """Validate references against repo_files catching broken links, case drift, and escapes."""
    exact, lower_map, dirs = _build_repo_index(repo_files)
    clean_refs = _validate_refs(refs)
    findings: list[dict[str, str]] = []
    valid_targets: set[str] = set()

    for ref in clean_refs:
        info = resolve_relative_ref(ref["source"], ref["target"])
        label = f"{info['source']} -> {ref['target']}"
        if info["has_backslash"]:
            findings.append(
                {
                    "code": "BACKSLASH_IN_REF",
                    "severity": "warning",
                    "ref": label,
                    "message": "Reference uses backslash separator instead of POSIX '/'.",
                }
            )
        if info["is_absolute"]:
            findings.append(
                {
                    "code": "ABSOLUTE_PATH_REF",
                    "severity": "error",
                    "ref": label,
                    "message": "Reference uses an absolute path instead of repo-relative path.",
                }
            )
            continue
        if info["escaped_root"]:
            findings.append(
                {
                    "code": "ROOT_ESCAPE_REF",
                    "severity": "error",
                    "ref": label,
                    "message": f"Reference escapes repository root ('{info['resolved']}').",
                }
            )
            continue
        resolved = info["resolved"].rstrip("/")
        if resolved in exact:
            valid_targets.add(resolved)
            continue
        if resolved in dirs:
            valid_targets.add(resolved)
            continue
        low_hits = lower_map.get(resolved.lower())
        if low_hits:
            findings.append(
                {
                    "code": "CASE_DRIFT_REF",
                    "severity": "error",
                    "ref": label,
                    "canonical": low_hits[0],
                    "message": f"Reference '{resolved}' matches only case-insensitively ('{low_hits[0]}').",
                }
            )
            continue
        findings.append(
            {
                "code": "BROKEN_REL_REF",
                "severity": "error",
                "ref": label,
                "message": f"Resolved target '{resolved}' does not exist in repo_files.",
            }
        )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "ref_count": len(clean_refs),
        "valid_target_count": len(valid_targets),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def find_orphan_files(
    repo_files: list[str],
    refs: list[dict[str, str]],
    ignore_prefixes: list[str] | None = None,
) -> dict[str, Any]:
    """Find files in repo_files not referenced by any valid relative link."""
    exact, _lower_map, _dirs = _build_repo_index(repo_files)
    clean_refs = _validate_refs(refs)
    ignores = tuple(_norm_repo_path(p) for p in (ignore_prefixes or []) if isinstance(p, str) and p.strip())

    referenced: set[str] = set()
    for ref in clean_refs:
        info = resolve_relative_ref(ref["source"], ref["target"])
        if not info["is_absolute"] and not info["escaped_root"]:
            target = info["resolved"].rstrip("/")
            if target in exact:
                referenced.add(target)

    orphans = [
        f
        for f in sorted(exact)
        if f not in referenced and not any(f.startswith(pfx) for pfx in ignores)
    ]
    return {
        "repo_file_count": len(exact),
        "referenced_count": len(referenced),
        "orphan_count": len(orphans),
        "orphans": orphans,
    }


def suggest_ref_fixes(
    repo_files: list[str],
    refs: list[dict[str, str]],
) -> dict[str, Any]:
    """Suggest corrected forward-slash exact-case targets for fixable references."""
    exact, lower_map, _dirs = _build_repo_index(repo_files)
    clean_refs = _validate_refs(refs)
    suggestions: list[dict[str, str]] = []

    for ref in clean_refs:
        info = resolve_relative_ref(ref["source"], ref["target"])
        if info["is_absolute"] or info["escaped_root"]:
            continue
        resolved = info["resolved"].rstrip("/")
        canonical = resolved if resolved in exact else (lower_map.get(resolved.lower(), [None])[0])
        if canonical and (canonical != resolved or info["has_backslash"]):
            src_dir = posixpath.dirname(info["source"])
            rel_fix = posixpath.relpath(canonical, src_dir) if src_dir else canonical
            suggestions.append(
                {
                    "source": info["source"],
                    "original_target": ref["target"],
                    "suggested_target": rel_fix,
                    "canonical_repo_path": canonical,
                }
            )

    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_repo_refs":
        return audit_repo_refs(repo_files=args["repo_files"], refs=args["refs"])
    if name == "resolve_relative_ref":
        return resolve_relative_ref(source=args["source"], target=args["target"])
    if name == "find_orphan_files":
        return find_orphan_files(
            repo_files=args["repo_files"],
            refs=args["refs"],
            ignore_prefixes=args.get("ignore_prefixes"),
        )
    if name == "suggest_ref_fixes":
        return suggest_ref_fixes(repo_files=args["repo_files"], refs=args["refs"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Repo Relative-Path & Broken-Ref Checker CLI")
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
