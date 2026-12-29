#!/usr/bin/env python3
"""Cross-OS CI Script Path & Quote Auditor (pure Python 3.12 stdlib).

Offline auditor for CI shell scripts checking unquoted path variables,
hardcoded /mnt or drive prefixes, backslashes, CRLF, and unsafe rm patterns.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-lint-ci"

BS = chr(92)
MNT_LIT_RE = re.compile(r"/mnt/[A-Za-z](?:/[^\s'\"]*)?")
DRIVE_LIT_RE = re.compile(r"\b[A-Za-z][:]/[^\s'\"]*")
BS_JOIN_RE = re.compile(r"[A-Za-z0-9_.-]+" + re.escape(BS) + r"[A-Za-z0-9_.-]+")
UNQUOTED_VAR_ARG_RE = re.compile(r'(?:^|[ \t])\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})(?:/[^\s"\']*)?')
RM_UNQUOTED_RE = re.compile(r"\brm[ \t]+-[A-Za-z]*r[A-Za-z]*[ \t]+(?![\"'])\$[A-Za-z_{]")
BARE_CD_RE = re.compile(r"^[ \t]*cd[ \t]+[^#\n;&|]+$")
PATH_TOKEN_RE = re.compile(r"(/mnt/[A-Za-z][^\s'\"]*|[A-Za-z][:]/[^\s'\"]*|/(?:srv|opt|tmp|var|usr|workspace)[^\s'\"]*)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_ci_script",
        "description": (
            "Audit CI shell commands for CRLF endings, unquoted variable paths, "
            "hardcoded /mnt or drive paths, backslash joins, bare cd, and unsafe rm."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "strict_cd": {"type": "boolean", "default": True},
            },
            "required": ["script"],
        },
    },
    {
        "name": "audit_ci_jobs",
        "description": (
            "Audit multiple named CI job entries and return aggregate pass/fail summary."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "check_path_literals",
        "description": (
            "Extract and classify absolute, /mnt, and drive-prefixed path literals "
            "from shell/CI script text."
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
        "name": "suggest_ci_fixes",
        "description": (
            "Generate quoting and portability fix suggestions for CI script issues."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
            },
            "required": ["script"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def _inside_double_quotes(line: str, index: int) -> bool:
    before = line[:index]
    return (before.count('"') % 2) == 1 or (before.count("'") % 2) == 1


def audit_ci_script(
    script: str,
    strict_cd: bool = True,
) -> dict[str, Any]:
    """Audit CI shell script text for cross-OS path and quoting hazards."""
    if not isinstance(script, str):
        raise ValueError("script must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = script.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "message": f"Detected {crlf_count} CRLF endings; CI shell scripts require LF.",
            "suggestion": "Normalize script line endings to LF.",
        })

    for line_no, raw in enumerate(script.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.lstrip()
        if not stripped or stripped.startswith("#"):
            continue

        if RM_UNQUOTED_RE.search(raw):
            findings.append({
                "code": "UNQUOTED_RM_TARGET",
                "severity": "error",
                "line": line_no,
                "message": "Recursive rm targets an unquoted variable expansion.",
                "suggestion": 'Guard with "${VAR:?}" or double-quote the target path.',
            })

        if MNT_LIT_RE.search(raw):
            findings.append({
                "code": "HARDCODED_MNT_PATH",
                "severity": "warning",
                "line": line_no,
                "message": "Hardcoded /mnt path hurts CI portability and DrvFs I/O speed.",
                "suggestion": "Pass workspace paths through a configurable variable.",
            })

        if DRIVE_LIT_RE.search(raw):
            findings.append({
                "code": "HARDCODED_DRIVE_PATH",
                "severity": "warning",
                "line": line_no,
                "message": "Hardcoded Windows drive path fails on Linux/macOS runners.",
                "suggestion": "Use repository-relative paths instead of drive prefixes.",
            })

        if BS_JOIN_RE.search(raw) and "printf" not in raw:
            findings.append({
                "code": "BACKSLASH_PATH_JOIN",
                "severity": "error",
                "line": line_no,
                "message": "Backslash path separator breaks POSIX shell parsing.",
                "suggestion": "Replace backslash separators with forward slashes '/'.",
            })

        if strict_cd and BARE_CD_RE.match(raw) and "||" not in raw and "&&" not in raw:
            findings.append({
                "code": "UNGUARDED_CD",
                "severity": "warning",
                "line": line_no,
                "message": "Bare 'cd' continues execution even if directory change fails.",
                "suggestion": "Add '|| exit 1' or enable 'set -e' at script start.",
            })

        for m in UNQUOTED_VAR_ARG_RE.finditer(raw):
            pos = m.start()
            if "=" in raw[:pos].split()[-1] if raw[:pos].split() else False:
                continue
            if not _inside_double_quotes(raw, pos + (len(m.group(0)) - len(m.group(0).lstrip()))):
                tok = m.group(0).strip()
                findings.append({
                    "code": "UNQUOTED_VAR_PATH",
                    "severity": "warning",
                    "line": line_no,
                    "message": f"Unquoted variable expansion {tok!r} breaks on paths with spaces.",
                    "suggestion": f'Wrap in double quotes: "{tok}".',
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def audit_ci_jobs(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit multiple named CI job scripts and aggregate pass/fail metrics."""
    if not isinstance(jobs, list):
        raise ValueError("jobs must be a list of objects")

    results: list[dict[str, Any]] = []
    failed = 0
    for idx, job in enumerate(jobs):
        if not isinstance(job, dict):
            raise ValueError(f"Job at index {idx} must be an object")
        name = str(job.get("name", f"job-{idx}")).strip()
        script = str(job.get("script", ""))
        audited = audit_ci_script(script)
        if not audited["valid"]:
            failed += 1
        results.append({
            "name": name,
            "valid": audited["valid"],
            "hygiene_score": audited["hygiene_score"],
            "finding_count": len(audited["findings"]),
            "findings": audited["findings"],
        })

    return {
        "job_count": len(results),
        "passed_count": len(results) - failed,
        "failed_count": failed,
        "all_valid": failed == 0,
        "jobs": results,
    }


def check_path_literals(script: str) -> dict[str, Any]:
    """Extract and classify path literals appearing inside a CI script."""
    if not isinstance(script, str):
        raise ValueError("script must be a string")

    found: list[dict[str, Any]] = []
    for line_no, raw in enumerate(script.replace("\r\n", "\n").split("\n"), start=1):
        if raw.lstrip().startswith("#"):
            continue
        for m in PATH_TOKEN_RE.finditer(raw):
            lit = m.group(1)
            if lit.startswith("/mnt/"):
                kind = "wsl_mnt"
            elif DRIVE_LIT_RE.match(lit):
                kind = "windows_drive"
            else:
                kind = "native_posix"
            found.append({"line": line_no, "path": lit, "kind": kind})

    return {
        "literal_count": len(found),
        "literals": found,
    }


def suggest_ci_fixes(script: str) -> dict[str, Any]:
    """Return actionable fix suggestions for issues found in script."""
    audited = audit_ci_script(script)
    suggestions = [
        {
            "line": f["line"],
            "code": f["code"],
            "suggestion": f["suggestion"],
        }
        for f in audited["findings"]
    ]
    return {
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the CI path/quote auditor."""
    args = arguments or {}
    if name == "audit_ci_script":
        return audit_ci_script(
            script=args["script"],
            strict_cd=bool(args.get("strict_cd", True)),
        )
    if name == "audit_ci_jobs":
        return audit_ci_jobs(jobs=args["jobs"])
    if name == "check_path_literals":
        return check_path_literals(script=args["script"])
    if name == "suggest_ci_fixes":
        return suggest_ci_fixes(script=args["script"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS CI Script Path & Quote Auditor")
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
