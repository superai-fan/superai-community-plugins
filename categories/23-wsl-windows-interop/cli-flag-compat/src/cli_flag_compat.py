#!/usr/bin/env python3
"""GNU vs BSD/Windows CLI Flag Portability Linter (pure Python 3.12 stdlib).

Offline scanner for GNU-only flags, BusyBox gaps, bashisms, and CRLF endings
with POSIX-portable rewrite suggestions.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cli-flag-compat"

ALL_TARGETS = ("posix", "gnu_linux", "bsd_macos", "alpine_busybox", "git_bash")

PORTABILITY_RULES: tuple[dict[str, Any], ...] = (
    {
        "id": "sed_in_place",
        "command": "sed",
        "pattern": re.compile(r"\bsed\s+-i(?:\s|$)"),
        "severity": "error",
        "breaks": ["bsd_macos", "posix"],
        "summary": "GNU 'sed -i' without backup suffix fails on BSD/macOS.",
        "rewrite": "Write to a temp file and mv it into place, or use Python for in-place edits.",
    },
    {
        "id": "date_gnu_d",
        "command": "date",
        "pattern": re.compile(r"\bdate\s+(?:[^#\n]*\s)?-d\b"),
        "severity": "error",
        "breaks": ["bsd_macos", "alpine_busybox", "posix"],
        "summary": "GNU 'date -d' is unsupported on BSD/macOS and BusyBox.",
        "rewrite": "Compute relative dates with Python datetime or pass ISO timestamps explicitly.",
    },
    {
        "id": "grep_pcre",
        "command": "grep",
        "pattern": re.compile(r"\bgrep\s+(?:-[A-Za-z]*P|--perl-regexp)\b"),
        "severity": "error",
        "breaks": ["bsd_macos", "alpine_busybox", "posix"],
        "summary": "GNU 'grep -P' (PCRE) is missing on BSD/macOS and BusyBox.",
        "rewrite": "Use POSIX ERE ('grep -E') or Python 're' for lookarounds and shorthand classes.",
    },
    {
        "id": "readlink_f",
        "command": "readlink",
        "pattern": re.compile(r"\breadlink\s+-f\b"),
        "severity": "warning",
        "breaks": ["bsd_macos", "posix"],
        "summary": "'readlink -f' fails on older BSD/macOS systems without GNU coreutils.",
        "rewrite": "Use 'python3 -c \"import os,sys; print(os.path.realpath(sys.argv[1]))\" <path>'.",
    },
    {
        "id": "xargs_r",
        "command": "xargs",
        "pattern": re.compile(r"\bxargs\s+(?:-[A-Za-z]*r|--no-run-if-empty)\b"),
        "severity": "warning",
        "breaks": ["bsd_macos", "posix"],
        "summary": "GNU 'xargs -r' is ignored or errors on BSD/macOS.",
        "rewrite": "Guard execution with a non-empty check or rely on BSD default empty-stdin skip.",
    },
    {
        "id": "stat_c",
        "command": "stat",
        "pattern": re.compile(r"\bstat\s+(?:-[A-Za-z]*c|--format)\b"),
        "severity": "error",
        "breaks": ["bsd_macos", "posix"],
        "summary": "GNU 'stat -c/--format' conflicts with BSD 'stat -f'.",
        "rewrite": "Use Python os.stat() to query size, mtime, and mode portably.",
    },
    {
        "id": "find_printf",
        "command": "find",
        "pattern": re.compile(r"\bfind\b[^#\n]*-printf\b"),
        "severity": "error",
        "breaks": ["bsd_macos", "alpine_busybox", "posix"],
        "summary": "GNU 'find -printf' is unavailable on BSD/macOS and BusyBox.",
        "rewrite": "Use 'find ... -print' piped to a POSIX loop or Python pathlib.",
    },
    {
        "id": "tar_sort",
        "command": "tar",
        "pattern": re.compile(r"\btar\b[^#\n]*--sort="),
        "severity": "warning",
        "breaks": ["bsd_macos", "alpine_busybox", "posix"],
        "summary": "'tar --sort=' is GNU tar specific.",
        "rewrite": "Feed a sorted file list via stdin or build reproducible archives with Python tarfile.",
    },
    {
        "id": "cp_parents",
        "command": "cp",
        "pattern": re.compile(r"\bcp\b[^#\n]*--parents\b"),
        "severity": "error",
        "breaks": ["bsd_macos", "alpine_busybox", "posix"],
        "summary": "GNU 'cp --parents' is unsupported on BSD/macOS and BusyBox.",
        "rewrite": "Use 'mkdir -p <dest>' followed by 'cp', or 'tar -cf - | tar -xf - -C <dest>'.",
    },
    {
        "id": "bash_double_bracket",
        "command": "sh",
        "pattern": re.compile(r"(?:^|[\s;|&])\[\[\s"),
        "severity": "warning",
        "breaks": ["posix", "alpine_busybox"],
        "summary": "'[[ ... ]]' is a Bash/Zsh extension not supported by POSIX /bin/sh or dash.",
        "rewrite": "Use POSIX '[ ... ]' with double-quoted variable expansions.",
    },
    {
        "id": "awk_inplace",
        "command": "awk",
        "pattern": re.compile(r"\bawk\b[^#\n]*-i\s+inplace\b"),
        "severity": "error",
        "breaks": ["bsd_macos", "alpine_busybox", "posix"],
        "summary": "'awk -i inplace' is gawk-only.",
        "rewrite": "Redirect awk output to a temp file and atomically replace the source file.",
    },
    {
        "id": "echo_e",
        "command": "echo",
        "pattern": re.compile(r"\becho\s+-e\b"),
        "severity": "info",
        "breaks": ["posix", "bsd_macos"],
        "summary": "'echo -e' behaves inconsistently across POSIX shells.",
        "rewrite": "Prefer 'printf' for portable escape sequences.",
    },
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_portability",
        "description": (
            "Scan shell script text for GNU-only flags, bashisms, and CRLF line "
            "endings that break on BSD/macOS, BusyBox, or strict POSIX shells."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "target": {
                    "type": "string",
                    "enum": ["all", "posix", "gnu_linux", "bsd_macos", "alpine_busybox", "git_bash"],
                    "default": "all",
                },
            },
            "required": ["script"],
        },
    },
    {
        "name": "suggest_rewrites",
        "description": (
            "Return portable rewrite suggestions for every non-portable construct "
            "detected in a shell script snippet."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
            },
            "required": ["script"],
        },
    },
    {
        "name": "matrix_compat_score",
        "description": (
            "Compute portability compatibility scores across posix, gnu_linux, "
            "bsd_macos, alpine_busybox, and git_bash."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
            },
            "required": ["script"],
        },
    },
    {
        "name": "lookup_flag_rule",
        "description": (
            "Look up portability rules and rewrite advice for a given CLI command "
            "(such as sed, date, grep, readlink, xargs, stat, find, tar, cp)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {"type": "string"},
            },
            "required": ["command"],
        },
    },
]


def _scan_script(script: str) -> tuple[list[dict[str, Any]], int]:
    if not isinstance(script, str):
        raise ValueError("script must be a string")
    crlf_count = script.count("\r\n")
    findings: list[dict[str, Any]] = []
    if crlf_count > 0:
        findings.append({
            "rule_id": "crlf_endings",
            "command": "file",
            "severity": "error",
            "line": 0,
            "breaks": ["posix", "gnu_linux", "bsd_macos", "alpine_busybox"],
            "snippet": "\\r\\n",
            "summary": f"Detected {crlf_count} CRLF line endings.",
            "rewrite": "Convert line endings to LF before executing under POSIX/WSL shells.",
        })

    for line_no, raw in enumerate(script.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        for rule in PORTABILITY_RULES:
            if rule["pattern"].search(raw):
                findings.append({
                    "rule_id": rule["id"],
                    "command": rule["command"],
                    "severity": rule["severity"],
                    "line": line_no,
                    "breaks": list(rule["breaks"]),
                    "snippet": stripped[:120],
                    "summary": rule["summary"],
                    "rewrite": rule["rewrite"],
                })
    return findings, crlf_count


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 20, "warning": 10, "info": 4}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_portability(script: str, target: str = "all") -> dict[str, Any]:
    """Audit shell script text for portability issues on the selected target."""
    if target != "all" and target not in ALL_TARGETS:
        raise ValueError(f"Unsupported target: {target}")

    all_findings, crlf_count = _scan_script(script)
    filtered = (
        all_findings
        if target == "all"
        else [f for f in all_findings if target in f["breaks"]]
    )
    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in filtered:
        severity_counts[item["severity"]] += 1

    return {
        "target": target,
        "crlf_count": crlf_count,
        "portable": severity_counts["error"] == 0 and severity_counts["warning"] == 0,
        "finding_count": len(filtered),
        "severity_counts": severity_counts,
        "findings": filtered,
        "portability_score": _score(filtered),
    }


def suggest_rewrites(script: str) -> dict[str, Any]:
    """Return concrete rewrite hints for non-portable script constructs."""
    findings, _ = _scan_script(script)
    suggestions = [
        {
            "line": f["line"],
            "rule_id": f["rule_id"],
            "command": f["command"],
            "snippet": f["snippet"],
            "rewrite": f["rewrite"],
        }
        for f in findings
    ]
    return {
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def matrix_compat_score(script: str) -> dict[str, Any]:
    """Score script compatibility across all five target OS/shell profiles."""
    findings, _ = _scan_script(script)
    matrix: dict[str, dict[str, Any]] = {}
    for target in ALL_TARGETS:
        impacts = [f for f in findings if target in f["breaks"]]
        score = _score(impacts)
        status = "pass" if not impacts else ("warn" if not any(i["severity"] == "error" for i in impacts) else "fail")
        matrix[target] = {
            "score": score,
            "status": status,
            "issue_count": len(impacts),
            "rule_ids": [i["rule_id"] for i in impacts],
        }
    avg_score = round(sum(v["score"] for v in matrix.values()) / len(matrix), 1)
    return {
        "overall_score": avg_score,
        "matrix": matrix,
    }


def lookup_flag_rule(command: str) -> dict[str, Any]:
    """Return portability rules matching a specific CLI command name."""
    cmd = command.strip().lower()
    if not cmd:
        raise ValueError("command must be non-empty")
    matches = [
        {
            "rule_id": r["id"],
            "command": r["command"],
            "severity": r["severity"],
            "breaks": list(r["breaks"]),
            "summary": r["summary"],
            "rewrite": r["rewrite"],
        }
        for r in PORTABILITY_RULES
        if r["command"] == cmd
    ]
    return {
        "command": cmd,
        "rule_count": len(matches),
        "rules": matches,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the portability linter."""
    args = arguments or {}
    if name == "audit_portability":
        return audit_portability(
            script=args["script"],
            target=args.get("target", "all"),
        )
    if name == "suggest_rewrites":
        return suggest_rewrites(script=args["script"])
    if name == "matrix_compat_score":
        return matrix_compat_score(script=args["script"])
    if name == "lookup_flag_rule":
        return lookup_flag_rule(command=args["command"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GNU vs BSD/Windows CLI Flag Portability Linter")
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
