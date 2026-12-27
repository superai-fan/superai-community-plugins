#!/usr/bin/env python3
"""Cross-OS .gitattributes & EditorConfig Builder (pure Python 3.12 stdlib).

Offline generator and auditor for .gitattributes and .editorconfig rulesets
enforcing clean LF/CRLF boundaries across Windows and WSL.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-crlf-gitattr-gen"

STACK_LF_EXTS: dict[str, tuple[str, ...]] = {
    "python": ("*.py", "*.pyi", "*.toml", "pyproject.toml"),
    "node": ("*.js", "*.mjs", "*.cjs", "*.ts", "*.tsx", "*.json"),
    "go": ("*.go", "go.mod", "go.sum"),
    "rust": ("*.rs", "Cargo.toml", "Cargo.lock"),
    "web": ("*.html", "*.css", "*.scss", "*.svg"),
    "docs": ("*.md", "*.yaml", "*.yml", "*.txt"),
    "shell": ("*.sh", "*.bash", "*.zsh", "Makefile"),
}
WIN_CRLF_EXTS: tuple[str, ...] = ("*.bat", "*.cmd", "*.ps1")
BINARY_EXTS: tuple[str, ...] = ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.pdf", "*.zip", "*.tar.gz", "*.woff2")

VALID_EOL = frozenset({"lf", "crlf", "cr"})
VALID_INDENT_STYLES = frozenset({"space", "tab"})
VALID_CHARSETS = frozenset({"utf-8", "utf-8-bom", "latin1", "utf-16be", "utf-16le"})
SECTION_RE = re.compile(r"^\[(.+)\]$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_gitattributes",
        "description": (
            "Build a normalized LF .gitattributes ruleset from stack profiles "
            "(python, node, go, rust, web, docs, shell, windows_scripts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "stacks": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["python", "node", "docs", "shell", "windows_scripts"],
                },
                "include_binary": {"type": "boolean", "default": True},
                "extra_lf": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
                "extra_crlf": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
            },
        },
    },
    {
        "name": "generate_editorconfig",
        "description": (
            "Build a clean .editorconfig file matching selected stack profiles "
            "with indent style/size, charset, and LF/CRLF line endings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "stacks": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["python", "node", "docs", "shell", "windows_scripts"],
                },
                "default_indent_size": {"type": "integer", "default": 2},
                "charset": {"type": "string", "default": "utf-8"},
            },
        },
    },
    {
        "name": "audit_gitattributes",
        "description": (
            "Audit .gitattributes content for CRLF endings, missing default text "
            "rule, duplicate patterns, and conflicting eol settings."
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
        "name": "audit_editorconfig",
        "description": (
            "Audit .editorconfig content for missing root=true, CRLF endings, "
            "invalid end_of_line/indent_style/charset values, and bad sizes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
]


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def generate_gitattributes(
    stacks: list[str] | None = None,
    include_binary: bool = True,
    extra_lf: list[str] | None = None,
    extra_crlf: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a clean LF .gitattributes ruleset for cross-OS repos."""
    chosen = [s.strip().lower() for s in (stacks or ["python", "node", "docs", "shell", "windows_scripts"])]
    lf_pats: list[str] = []
    seen_lf: set[str] = set()
    for stack in chosen:
        for pat in STACK_LF_EXTS.get(stack, ()):
            if pat not in seen_lf:
                seen_lf.add(pat)
                lf_pats.append(pat)
    for pat in extra_lf or []:
        clean = str(pat).strip()
        if clean and clean not in seen_lf:
            seen_lf.add(clean)
            lf_pats.append(clean)

    crlf_pats: list[str] = []
    seen_crlf: set[str] = set()
    if "windows_scripts" in chosen:
        for pat in WIN_CRLF_EXTS:
            seen_crlf.add(pat)
            crlf_pats.append(pat)
    for pat in extra_crlf or []:
        clean = str(pat).strip()
        if clean and clean not in seen_crlf:
            seen_crlf.add(clean)
            crlf_pats.append(clean)

    lines = [
        "# Generated by superai-crlf-gitattr-gen",
        "* text=auto eol=lf",
    ]
    if lf_pats:
        lines.append("")
        lines.append("# POSIX code, configs, and scripts")
        for pat in lf_pats:
            lines.append(f"{pat} text eol=lf")
    if crlf_pats:
        lines.append("")
        lines.append("# Windows command scripts")
        for pat in crlf_pats:
            lines.append(f"{pat} text eol=crlf")
    if include_binary:
        lines.append("")
        lines.append("# Binary assets")
        for pat in BINARY_EXTS:
            lines.append(f"{pat} binary")

    content = "\n".join(lines) + "\n"
    return {
        "lf_rule_count": len(lf_pats),
        "crlf_rule_count": len(crlf_pats),
        "binary_rule_count": len(BINARY_EXTS) if include_binary else 0,
        "content": content,
    }


def generate_editorconfig(
    stacks: list[str] | None = None,
    default_indent_size: int = 2,
    charset: str = "utf-8",
) -> dict[str, Any]:
    """Generate a clean .editorconfig matching repo stacks."""
    if charset.lower() not in VALID_CHARSETS:
        raise ValueError(f"Unsupported charset: {charset}")
    if default_indent_size < 1 or default_indent_size > 8:
        raise ValueError("default_indent_size must be between 1 and 8")

    chosen = {s.strip().lower() for s in (stacks or ["python", "node", "docs", "shell", "windows_scripts"])}
    lines = [
        "# Generated by superai-crlf-gitattr-gen",
        "root = true",
        "",
        "[*]",
        f"charset = {charset.lower()}",
        "end_of_line = lf",
        "indent_style = space",
        f"indent_size = {default_indent_size}",
        "insert_final_newline = true",
        "trim_trailing_whitespace = true",
    ]
    if "python" in chosen:
        lines.extend(["", "[*.{py,pyi}]", "indent_size = 4"])
    if "go" in chosen or "shell" in chosen:
        lines.extend(["", "[Makefile]", "indent_style = tab"])
    if "go" in chosen:
        lines.extend(["", "[*.go]", "indent_style = tab"])
    if "rust" in chosen:
        lines.extend(["", "[*.rs]", "indent_size = 4"])
    if "docs" in chosen:
        lines.extend(["", "[*.md]", "trim_trailing_whitespace = false"])
    if "windows_scripts" in chosen:
        lines.extend(["", "[*.{bat,cmd,ps1}]", "end_of_line = crlf"])

    content = "\n".join(lines) + "\n"
    return {
        "stacks": sorted(chosen),
        "content": content,
        "audit": audit_editorconfig(content),
    }


def audit_gitattributes(content: str) -> dict[str, Any]:
    """Audit .gitattributes text for CRLF, duplicates, and conflicts."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = content.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "message": f"Detected {crlf_count} CRLF endings in .gitattributes.",
        })

    seen: dict[str, tuple[int, str | None]] = {}
    has_default = False
    has_sh_lf = False

    for line_no, raw in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        pat = parts[0]
        attrs = parts[1:]
        eol_val = None
        for attr in attrs:
            if attr.lower().startswith("eol="):
                eol_val = attr.split("=", 1)[1].lower()
                if eol_val not in VALID_EOL:
                    findings.append({
                        "code": "INVALID_EOL_VALUE",
                        "severity": "error",
                        "line": line_no,
                        "message": f"Unsupported eol value {eol_val!r} for {pat}.",
                    })
        if pat == "*" and any(a.startswith("text") for a in attrs):
            has_default = True
        if pat == "*.sh" and eol_val == "lf":
            has_sh_lf = True
        if pat == "*.sh" and eol_val == "crlf":
            findings.append({
                "code": "SHELL_SCRIPT_CRLF",
                "severity": "error",
                "line": line_no,
                "message": "Shell scripts (*.sh) must use eol=lf to run inside WSL.",
            })

        if pat in seen:
            prev_line, prev_eol = seen[pat]
            if prev_eol and eol_val and prev_eol != eol_val:
                findings.append({
                    "code": "CONFLICTING_EOL_RULE",
                    "severity": "error",
                    "line": line_no,
                    "message": f"Conflicting eol for {pat!r}: {prev_eol} (line {prev_line}) vs {eol_val}.",
                })
            else:
                findings.append({
                    "code": "DUPLICATE_PATTERN",
                    "severity": "warning",
                    "line": line_no,
                    "message": f"Duplicate pattern {pat!r} (first on line {prev_line}).",
                })
        else:
            seen[pat] = (line_no, eol_val)

    if not has_default:
        findings.append({
            "code": "MISSING_DEFAULT_TEXT_RULE",
            "severity": "warning",
            "line": 0,
            "message": "Add '* text=auto eol=lf' as a safe cross-OS default.",
        })
    if not has_sh_lf:
        findings.append({
            "code": "MISSING_SHELL_LF_RULE",
            "severity": "info",
            "line": 0,
            "message": "Consider explicitly pinning '*.sh text eol=lf'.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "rule_count": len(seen),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def audit_editorconfig(content: str) -> dict[str, Any]:
    """Audit .editorconfig text for root flag, CRLF, and valid option values."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = content.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "error",
            "line": 0,
            "message": f"Detected {crlf_count} CRLF endings in .editorconfig.",
        })

    has_root = False
    section_count = 0
    current_section: str | None = None

    for line_no, raw in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith(";"):
            continue
        sm = SECTION_RE.match(stripped)
        if sm:
            current_section = sm.group(1)
            section_count += 1
            continue
        if "=" not in stripped:
            findings.append({
                "code": "MALFORMED_LINE",
                "severity": "error",
                "line": line_no,
                "message": f"Line {line_no} is missing '=' separator.",
            })
            continue
        key, val = stripped.split("=", 1)
        k = key.strip().lower()
        v = val.strip().lower()
        if current_section is None:
            if k == "root" and v == "true":
                has_root = True
            continue
        if k == "end_of_line" and v not in VALID_EOL:
            findings.append({
                "code": "INVALID_END_OF_LINE",
                "severity": "error",
                "line": line_no,
                "message": f"Invalid end_of_line value {v!r}.",
            })
        elif k == "indent_style" and v not in VALID_INDENT_STYLES:
            findings.append({
                "code": "INVALID_INDENT_STYLE",
                "severity": "error",
                "line": line_no,
                "message": f"Invalid indent_style value {v!r}.",
            })
        elif k == "charset" and v not in VALID_CHARSETS:
            findings.append({
                "code": "INVALID_CHARSET",
                "severity": "error",
                "line": line_no,
                "message": f"Invalid charset value {v!r}.",
            })
        elif k == "indent_size" and v != "tab" and (not v.isdigit() or int(v) < 1):
            findings.append({
                "code": "INVALID_INDENT_SIZE",
                "severity": "error",
                "line": line_no,
                "message": f"Invalid indent_size value {v!r}.",
            })

    if not has_root:
        findings.append({
            "code": "MISSING_ROOT_TRUE",
            "severity": "warning",
            "line": 0,
            "message": "Set 'root = true' at top of .editorconfig to stop parent lookup.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "section_count": section_count,
        "has_root": has_root,
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the gitattributes/editorconfig builder."""
    args = arguments or {}
    if name == "generate_gitattributes":
        return generate_gitattributes(
            stacks=args.get("stacks"),
            include_binary=bool(args.get("include_binary", True)),
            extra_lf=args.get("extra_lf"),
            extra_crlf=args.get("extra_crlf"),
        )
    if name == "generate_editorconfig":
        return generate_editorconfig(
            stacks=args.get("stacks"),
            default_indent_size=int(args.get("default_indent_size", 2)),
            charset=args.get("charset", "utf-8"),
        )
    if name == "audit_gitattributes":
        return audit_gitattributes(content=args["content"])
    if name == "audit_editorconfig":
        return audit_editorconfig(content=args["content"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS .gitattributes & EditorConfig Builder")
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
