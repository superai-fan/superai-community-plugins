#!/usr/bin/env python3
"""Cross-OS Shell Variable Expansion Auditor (pure Python 3.12 stdlib).

Offline auditor and converter for cross-OS environment variable expansion
styles (%VAR%, $VAR, ${VAR}, ${VAR:-default}, ${VAR:?msg}).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-env-var-lint"

WIN_PCT_RE = re.compile(r"%([A-Za-z_][A-Za-z0-9_]*)%")
POSIX_BRACE_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?:([:?+-]=?)([^}]*))?\}")
POSIX_BARE_RE = re.compile(r"(?<!\$)\$([A-Za-z_][A-Za-z0-9_]*)(?![A-Za-z0-9_])")
VALID_STYLES = frozenset({"posix_braced", "posix_bare", "win_percent"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_var_expansions",
        "description": (
            "Audit script or config text for mixed %VAR%/$VAR expansion styles, "
            "unbalanced braces, unquoted expansions, and missing default guards."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "target_os": {
                    "type": "string",
                    "enum": ["posix", "windows", "auto"],
                    "default": "auto",
                },
            },
            "required": ["content"],
        },
    },
    {
        "name": "extract_referenced_vars",
        "description": (
            "Extract referenced environment variable names grouped by syntax "
            "style (win_percent, posix_braced, posix_bare)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "convert_var_syntax",
        "description": (
            "Convert environment variable expansions between posix_braced, "
            "posix_bare, and win_percent notations."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "target_style": {
                    "type": "string",
                    "enum": ["posix_braced", "posix_bare", "win_percent"],
                    "default": "posix_braced",
                },
            },
            "required": ["content"],
        },
    },
    {
        "name": "check_declared_vars",
        "description": (
            "Verify that all referenced environment variables exist in a "
            "declared allowlist."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "declared": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["content", "declared"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def extract_referenced_vars(content: str) -> dict[str, Any]:
    """Extract referenced variable names grouped by syntax style."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    win_vars: set[str] = set()
    braced_vars: set[str] = set()
    bare_vars: set[str] = set()

    for raw in content.replace("\r\n", "\n").split("\n"):
        if raw.lstrip().startswith("#"):
            continue
        win_vars.update(m.group(1) for m in WIN_PCT_RE.finditer(raw))
        braced_vars.update(m.group(1) for m in POSIX_BRACE_RE.finditer(raw))
        masked = POSIX_BRACE_RE.sub("", raw)
        bare_vars.update(m.group(1) for m in POSIX_BARE_RE.finditer(masked))

    all_vars = sorted(win_vars | braced_vars | bare_vars)
    return {
        "total_unique": len(all_vars),
        "all_vars": all_vars,
        "win_percent": sorted(win_vars),
        "posix_braced": sorted(braced_vars),
        "posix_bare": sorted(bare_vars),
    }


def _is_quoted(line: str, index: int) -> bool:
    before = line[:index]
    return (before.count('"') % 2) == 1 or (before.count("'") % 2) == 1


def audit_var_expansions(
    content: str,
    target_os: str = "auto",
) -> dict[str, Any]:
    """Audit text for cross-OS variable expansion syntax conflicts and risks."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if target_os not in ("posix", "windows", "auto"):
        raise ValueError(f"Unsupported target_os: {target_os}")

    findings: list[dict[str, Any]] = []
    extracted = extract_referenced_vars(content)
    has_win = bool(extracted["win_percent"])
    has_posix = bool(extracted["posix_braced"] or extracted["posix_bare"])

    if has_win and has_posix:
        findings.append({
            "code": "MIXED_EXPANSION_STYLES",
            "severity": "error",
            "line": 0,
            "message": "Document mixes Windows %VAR% and POSIX $VAR/${VAR} syntax.",
        })
    elif target_os == "posix" and has_win:
        findings.append({
            "code": "WIN_SYNTAX_IN_POSIX_TARGET",
            "severity": "error",
            "line": 0,
            "message": "Windows %VAR% syntax does not expand under POSIX/WSL shells.",
        })
    elif target_os == "windows" and has_posix:
        findings.append({
            "code": "POSIX_SYNTAX_IN_WINDOWS_TARGET",
            "severity": "error",
            "line": 0,
            "message": "POSIX $VAR/${VAR} syntax does not expand in Windows batch scripts.",
        })

    for line_no, raw in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        if raw.lstrip().startswith("#"):
            continue
        if raw.count("${") != raw.count("}") and "${" in raw:
            findings.append({
                "code": "UNBALANCED_BRACE_EXPANSION",
                "severity": "error",
                "line": line_no,
                "message": "Unbalanced '${' expansion without matching '}'.",
            })
        for m in POSIX_BRACE_RE.finditer(raw):
            op = m.group(2) or ""
            if not op:
                findings.append({
                    "code": "MISSING_DEFAULT_OR_GUARD",
                    "severity": "info",
                    "line": line_no,
                    "message": f"${{{m.group(1)}}} has no default (':-') or required guard (':?').",
                })
            if not _is_quoted(raw, m.start()):
                findings.append({
                    "code": "UNQUOTED_EXPANSION",
                    "severity": "warning",
                    "line": line_no,
                    "message": f"Expansion {m.group(0)!r} is unquoted and may word-split.",
                })
        masked = POSIX_BRACE_RE.sub(lambda mm: " " * len(mm.group(0)), raw)
        for m in POSIX_BARE_RE.finditer(masked):
            if not _is_quoted(raw, m.start()):
                findings.append({
                    "code": "UNQUOTED_BARE_VAR",
                    "severity": "warning",
                    "line": line_no,
                    "message": f"Bare expansion ${m.group(1)} is unquoted; prefer \"${{{m.group(1)}}}\".",
                })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "target_os": target_os,
        "valid": severity_counts["error"] == 0,
        "referenced_count": extracted["total_unique"],
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def convert_var_syntax(
    content: str,
    target_style: str = "posix_braced",
) -> dict[str, Any]:
    """Convert variable expansions in text to the chosen syntax style."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if target_style not in VALID_STYLES:
        raise ValueError(f"Unsupported target_style: {target_style}")

    replacements = 0

    def _fmt(name: str, op: str = "", default: str = "") -> str:
        nonlocal replacements
        replacements += 1
        if target_style == "posix_braced":
            return f"${{{name}{op}{default}}}" if op else f"${{{name}}}"
        if target_style == "posix_bare":
            return f"${name}"
        return f"%{name}%"

    out = WIN_PCT_RE.sub(lambda m: _fmt(m.group(1)), content)
    out = POSIX_BRACE_RE.sub(lambda m: _fmt(m.group(1), m.group(2) or "", m.group(3) or ""), out)
    if target_style != "posix_bare":
        out = POSIX_BARE_RE.sub(lambda m: _fmt(m.group(1)), out)

    return {
        "target_style": target_style,
        "replacements": replacements,
        "converted_content": out,
    }


def check_declared_vars(
    content: str,
    declared: list[str],
) -> dict[str, Any]:
    """Check referenced variables against an allowlist of declared vars."""
    if not isinstance(declared, list):
        raise ValueError("declared must be a list of strings")

    extracted = extract_referenced_vars(content)
    declared_set = {str(v).strip() for v in declared if str(v).strip()}
    referenced_set = set(extracted["all_vars"])
    undeclared = sorted(referenced_set - declared_set)
    unused = sorted(declared_set - referenced_set)

    return {
        "valid": not undeclared,
        "referenced_count": len(referenced_set),
        "declared_count": len(declared_set),
        "undeclared_vars": undeclared,
        "unused_declared_vars": unused,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the variable expansion auditor."""
    args = arguments or {}
    if name == "audit_var_expansions":
        return audit_var_expansions(
            content=args["content"],
            target_os=args.get("target_os", "auto"),
        )
    if name == "extract_referenced_vars":
        return extract_referenced_vars(content=args["content"])
    if name == "convert_var_syntax":
        return convert_var_syntax(
            content=args["content"],
            target_style=args.get("target_style", "posix_braced"),
        )
    if name == "check_declared_vars":
        return check_declared_vars(
            content=args["content"],
            declared=args["declared"],
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Shell Variable Expansion Auditor")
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
