"""Cross-OS Build/Test Glob Pattern Tester plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-glob-qa"

BS = chr(92)
WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[/]")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "match_glob_cross_os",
        "description": "Test a glob pattern (**, *, ?, [abc]) under POSIX case-sensitive and Windows case-insensitive semantics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Glob pattern to test.",
                },
                "files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of candidate repository-relative file paths.",
                },
            },
            "required": ["pattern", "files"],
        },
    },
    {
        "name": "audit_glob_ruleset",
        "description": "Audit include/exclude glob sets for dead patterns, OS case drift, syntax warnings, and missed expected files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Include glob patterns.",
                },
                "exclude": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional exclude glob patterns.",
                },
                "files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Candidate file paths.",
                },
                "expected_matches": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional files expected to match on POSIX.",
                },
            },
            "required": ["include", "files"],
        },
    },
    {
        "name": "diff_glob_patterns",
        "description": "Compare two glob patterns over a shared file list and report added, removed, and common matches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern_a": {
                    "type": "string",
                    "description": "Baseline glob pattern.",
                },
                "pattern_b": {
                    "type": "string",
                    "description": "Updated glob pattern.",
                },
                "files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Shared candidate file list.",
                },
                "case_sensitive": {
                    "type": "boolean",
                    "description": "Use POSIX case-sensitive matching (default true).",
                },
            },
            "required": ["pattern_a", "pattern_b", "files"],
        },
    },
    {
        "name": "lint_glob_syntax",
        "description": "Validate glob pattern strings for backslash separators, absolute roots, traversal segments, and unclosed brackets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patterns": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of glob patterns to lint.",
                },
            },
            "required": ["patterns"],
        },
    },
]


def _normalize_rel(path: str) -> str:
    clean = path.strip().replace(BS, "/")
    while clean.startswith("./"):
        clean = clean[2:]
    return re.sub(r"/+", "/", clean)


def _glob_to_regex(pattern: str, case_sensitive: bool) -> re.Pattern[str]:
    norm = _normalize_rel(pattern)
    out: list[str] = ["^"]
    i = 0
    n = len(norm)
    while i < n:
        ch = norm[i]
        if ch == "*":
            if i + 1 < n and norm[i + 1] == "*":
                if i + 2 < n and norm[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        elif ch == "[":
            end = norm.find("]", i + 1)
            if end == -1:
                out.append(re.escape(ch))
                i += 1
            else:
                body = norm[i + 1 : end]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append(f"[{body}]")
                i = end + 1
        else:
            out.append(re.escape(ch))
            i += 1
    out.append("$")
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile("".join(out), flags)


def _has_unclosed_bracket(pattern: str) -> bool:
    in_class = False
    for ch in pattern:
        if ch == "[" and not in_class:
            in_class = True
        elif ch == "]" and in_class:
            in_class = False
    return in_class


def lint_glob_syntax(patterns: list[str]) -> dict[str, Any]:
    """Check glob patterns for cross-OS portability and syntax mistakes."""
    if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
        raise ValueError("patterns must be a list of strings")

    findings: list[dict[str, str]] = []
    for pat in patterns:
        if not pat.strip():
            findings.append(
                {
                    "code": "EMPTY_PATTERN",
                    "severity": "error",
                    "pattern": pat,
                    "message": "Glob pattern must not be empty.",
                }
            )
            continue
        if BS in pat:
            findings.append(
                {
                    "code": "BACKSLASH_IN_GLOB",
                    "severity": "warning",
                    "pattern": pat,
                    "message": "Use POSIX '/' separators inside cross-OS glob patterns.",
                }
            )
        norm = pat.strip().replace(BS, "/")
        if norm.startswith("/") or WIN_DRIVE_RE.match(norm):
            findings.append(
                {
                    "code": "ABSOLUTE_GLOB_PATTERN",
                    "severity": "warning",
                    "pattern": pat,
                    "message": "Absolute glob pattern breaks across different checkout roots.",
                }
            )
        if ".." in norm.split("/"):
            findings.append(
                {
                    "code": "TRAVERSAL_IN_GLOB",
                    "severity": "warning",
                    "pattern": pat,
                    "message": "Parent '..' segment in glob may escape repo boundary.",
                }
            )
        if _has_unclosed_bracket(norm):
            findings.append(
                {
                    "code": "UNCLOSED_CHAR_CLASS",
                    "severity": "error",
                    "pattern": pat,
                    "message": "Unclosed '[' character class in glob pattern.",
                }
            )
        if "***" in norm:
            findings.append(
                {
                    "code": "REDUNDANT_TRIPLE_STAR",
                    "severity": "info",
                    "pattern": pat,
                    "message": "Triple wildcard '***' is redundant; prefer '**'.",
                }
            )

    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "pattern_count": len(patterns),
        "error_count": errors,
        "status": "pass" if errors == 0 else "fail",
        "findings": findings,
    }


def match_glob_cross_os(pattern: str, files: list[str]) -> dict[str, Any]:
    """Compare matches of a glob pattern on POSIX vs Windows case rules."""
    if not isinstance(pattern, str) or not pattern.strip():
        raise ValueError("pattern must be a non-empty string")
    if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
        raise ValueError("files must be a list of strings")

    re_posix = _glob_to_regex(pattern, case_sensitive=True)
    re_win = _glob_to_regex(pattern, case_sensitive=False)
    posix_matches: list[str] = []
    win_matches: list[str] = []

    for raw in files:
        norm = _normalize_rel(raw)
        if re_posix.match(norm):
            posix_matches.append(norm)
        if re_win.match(norm):
            win_matches.append(norm)

    posix_set = set(posix_matches)
    case_drift = [p for p in win_matches if p not in posix_set]
    return {
        "pattern": pattern,
        "posix_matches": posix_matches,
        "windows_matches": win_matches,
        "case_drift_files": case_drift,
        "has_case_drift": bool(case_drift),
        "posix_count": len(posix_matches),
        "windows_count": len(win_matches),
    }


def audit_glob_ruleset(
    include: list[str],
    files: list[str],
    exclude: list[str] | None = None,
    expected_matches: list[str] | None = None,
) -> dict[str, Any]:
    """Audit include/exclude glob sets for dead patterns, case drift, and missed files."""
    if not isinstance(include, list) or not include or not all(isinstance(p, str) for p in include):
        raise ValueError("include must be a non-empty list of strings")
    if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
        raise ValueError("files must be a list of strings")
    exc = exclude or []
    if not isinstance(exc, list) or not all(isinstance(p, str) for p in exc):
        raise ValueError("exclude must be a list of strings")

    findings: list[dict[str, str]] = []
    syntax = lint_glob_syntax(include + exc)
    findings.extend(
        {
            "code": f["code"],
            "severity": f["severity"],
            "target": f["pattern"],
            "message": f["message"],
        }
        for f in syntax["findings"]
    )

    posix_included: set[str] = set()
    win_included: set[str] = set()
    for pat in include:
        res = match_glob_cross_os(pat, files)
        if not res["win_matches" if "win_matches" in res else "windows_matches"]:
            findings.append(
                {
                    "code": "DEAD_INCLUDE_PATTERN",
                    "severity": "warning",
                    "target": pat,
                    "message": f"Include pattern '{pat}' matched zero files on both POSIX and Windows.",
                }
            )
        if res["has_case_drift"]:
            findings.append(
                {
                    "code": "CASE_DRIFT_INCLUDE",
                    "severity": "error",
                    "target": pat,
                    "message": f"Pattern '{pat}' matches extra files only when case-insensitive: {res['case_drift_files']}.",
                }
            )
        posix_included.update(res["posix_matches"])
        win_included.update(res["windows_matches"])

    posix_excluded: set[str] = set()
    win_excluded: set[str] = set()
    for pat in exc:
        res = match_glob_cross_os(pat, files)
        if not res["windows_matches"]:
            findings.append(
                {
                    "code": "UNUSED_EXCLUDE_PATTERN",
                    "severity": "info",
                    "target": pat,
                    "message": f"Exclude pattern '{pat}' did not match any candidate file.",
                }
            )
        if res["has_case_drift"]:
            findings.append(
                {
                    "code": "CASE_DRIFT_EXCLUDE",
                    "severity": "warning",
                    "target": pat,
                    "message": f"Exclude '{pat}' behaves differently across OS casing: {res['case_drift_files']}.",
                }
            )
        posix_excluded.update(res["posix_matches"])
        win_excluded.update(res["windows_matches"])

    final_posix = sorted(posix_included - posix_excluded)
    final_win = sorted(win_included - win_excluded)

    if expected_matches:
        final_set = set(final_posix)
        for target in expected_matches:
            norm_t = _normalize_rel(target)
            if norm_t not in final_set:
                findings.append(
                    {
                        "code": "EXPECTED_FILE_MISSED",
                        "severity": "error",
                        "target": norm_t,
                        "message": f"Expected file '{norm_t}' was not selected under POSIX rules.",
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
        "final_posix": final_posix,
        "final_windows": final_win,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def diff_glob_patterns(
    pattern_a: str,
    pattern_b: str,
    files: list[str],
    case_sensitive: bool = True,
) -> dict[str, Any]:
    """Diff matched files between pattern_a and pattern_b."""
    if not isinstance(pattern_a, str) or not isinstance(pattern_b, str):
        raise ValueError("pattern_a and pattern_b must be strings")
    if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
        raise ValueError("files must be a list of strings")

    re_a = _glob_to_regex(pattern_a, case_sensitive)
    re_b = _glob_to_regex(pattern_b, case_sensitive)
    norm_files = [_normalize_rel(f) for f in files]
    set_a = {f for f in norm_files if re_a.match(f)}
    set_b = {f for f in norm_files if re_b.match(f)}

    return {
        "pattern_a": pattern_a,
        "pattern_b": pattern_b,
        "case_sensitive": bool(case_sensitive),
        "added": sorted(set_b - set_a),
        "removed": sorted(set_a - set_b),
        "common": sorted(set_a & set_b),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "match_glob_cross_os":
        return match_glob_cross_os(pattern=args["pattern"], files=args["files"])
    if name == "audit_glob_ruleset":
        return audit_glob_ruleset(
            include=args["include"],
            files=args["files"],
            exclude=args.get("exclude"),
            expected_matches=args.get("expected_matches"),
        )
    if name == "diff_glob_patterns":
        return diff_glob_patterns(
            pattern_a=args["pattern_a"],
            pattern_b=args["pattern_b"],
            files=args["files"],
            case_sensitive=bool(args.get("case_sensitive", True)),
        )
    if name == "lint_glob_syntax":
        return lint_glob_syntax(patterns=args["patterns"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Build/Test Glob Pattern Tester CLI")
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
