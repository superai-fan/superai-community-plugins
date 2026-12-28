"""Pure-Python AST argparse CLI contract auditor (superai-py-cli-contract)."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-py-cli-contract"

_KEBAB_FLAG_RE = re.compile(r"^--[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cli_contract",
        "description": "Audit argparse CLI source for AC001-AC006 contract issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "extract_cli_options",
        "description": "Extract add_argument() definitions with type, default, choices, and help text.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "generate_usage_table",
        "description": "Render a Markdown CLI reference table directly from parsed argparse options.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "check_flag_consistency",
        "description": "Audit flag casing (kebab-case) and duplicate option registrations.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "audit_cli_batch",
        "description": "Scan multiple {path, source} CLI files and rank contract scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}, "source": {"type": "string"}},
                        "required": ["path", "source"],
                    },
                }
            },
            "required": ["files"],
        },
    },
]


def _extract_parser_and_options(source: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    parsers: list[dict[str, Any]] = []
    options: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func_attr = node.func.attr if isinstance(node.func, ast.Attribute) else (
            node.func.id if isinstance(node.func, ast.Name) else ""
        )
        kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg}
        if func_attr == "ArgumentParser":
            desc = ""
            desc_node = kw_map.get("description")
            if isinstance(desc_node, ast.Constant) and isinstance(desc_node.value, str):
                desc = desc_node.value
            parsers.append({"line": node.lineno, "has_description": bool(desc.strip()), "description": desc})
        elif func_attr == "add_argument":
            flags = [
                arg.value for arg in node.args
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
            ]
            if not flags:
                continue
            help_node = kw_map.get("help")
            help_text = help_node.value if isinstance(help_node, ast.Constant) and isinstance(help_node.value, str) else ""
            type_node = kw_map.get("type")
            action_node = kw_map.get("action")
            choices_node = kw_map.get("choices")
            default_node = kw_map.get("default")
            req_node = kw_map.get("required")
            is_required = isinstance(req_node, ast.Constant) and req_node.value is True
            options.append({
                "line": node.lineno,
                "flags": flags,
                "is_option": any(f.startswith("-") for f in flags),
                "help": help_text,
                "has_type": type_node is not None,
                "type": ast.unparse(type_node) if type_node is not None else "",
                "has_action": action_node is not None,
                "action": ast.unparse(action_node) if action_node is not None else "",
                "has_choices": choices_node is not None,
                "choices": ast.unparse(choices_node) if choices_node is not None else "",
                "has_default": default_node is not None,
                "default": ast.unparse(default_node) if default_node is not None else "",
                "required": is_required,
            })
    options.sort(key=lambda o: (o["line"], o["flags"][0]))
    return parsers, options


def extract_cli_options(source: str) -> dict[str, Any]:
    parsers, options = _extract_parser_and_options(source)
    return {
        "parser_count": len(parsers),
        "option_count": len(options),
        "parsers": parsers,
        "options": options,
    }


def audit_cli_contract(source: str) -> dict[str, Any]:
    parsers, options = _extract_parser_and_options(source)
    findings: list[dict[str, Any]] = []
    seen_flags: dict[str, int] = {}

    for p in parsers:
        if not p["has_description"]:
            findings.append({
                "rule": "AC006",
                "severity": "low",
                "line": p["line"],
                "flag": "ArgumentParser",
                "message": "ArgumentParser() omits description= text.",
            })

    for opt in options:
        primary = opt["flags"][0]
        if not opt["help"].strip():
            findings.append({
                "rule": "AC001",
                "severity": "medium",
                "line": opt["line"],
                "flag": primary,
                "message": f"Option '{primary}' lacks help= documentation.",
            })
        for flag in opt["flags"]:
            if flag in seen_flags:
                findings.append({
                    "rule": "AC003",
                    "severity": "high",
                    "line": opt["line"],
                    "flag": flag,
                    "message": f"Duplicate flag '{flag}' already registered at line {seen_flags[flag]}.",
                })
            seen_flags[flag] = opt["line"]
            if flag.startswith("--") and not _KEBAB_FLAG_RE.match(flag):
                findings.append({
                    "rule": "AC002",
                    "severity": "low",
                    "line": opt["line"],
                    "flag": flag,
                    "message": f"Long flag '{flag}' should use lowercase --kebab-case.",
                })
        if opt["is_option"] and not (opt["has_type"] or opt["has_action"] or opt["has_choices"]):
            findings.append({
                "rule": "AC004",
                "severity": "low",
                "line": opt["line"],
                "flag": primary,
                "message": f"Value option '{primary}' omits explicit type=, action=, or choices=.",
            })
        if opt["required"] and opt["has_default"]:
            findings.append({
                "rule": "AC005",
                "severity": "medium",
                "line": opt["line"],
                "flag": primary,
                "message": f"Option '{primary}' specifies both required=True and default=.",
            })

    findings.sort(key=lambda f: (f["line"], f["rule"], f["flag"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 4) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "option_count": len(options),
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def check_flag_consistency(source: str) -> dict[str, Any]:
    rep = audit_cli_contract(source)
    hits = [f for f in rep["findings"] if f["rule"] in {"AC002", "AC003"}]
    return {"issue_count": len(hits), "findings": hits}


def generate_usage_table(source: str) -> dict[str, Any]:
    parsers, options = _extract_parser_and_options(source)
    lines = [
        "| Flag | Type / Action | Default | Required | Help |",
        "|------|---------------|---------|----------|------|",
    ]
    for opt in options:
        flags = ", ".join(f"`{f}`" for f in opt["flags"])
        kind = opt["type"] or opt["action"] or opt["choices"] or "str"
        default = opt["default"] or "—"
        req = "yes" if opt["required"] else "no"
        help_txt = opt["help"] or "(missing)"
        lines.append(f"| {flags} | `{kind}` | `{default}` | {req} | {help_txt} |")
    if not options:
        lines.append("| (none) | — | — | — | No add_argument() options found |")
    return {
        "description": parsers[0]["description"] if parsers else "",
        "option_count": len(options),
        "markdown": "\n".join(lines),
    }


def audit_cli_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = audit_cli_contract(entry.get("source", ""))
        rows.append({
            "path": path,
            "score": rep["score"],
            "option_count": rep["option_count"],
            "finding_count": rep["finding_count"],
        })
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_files": rows,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_cli_contract":
            result = audit_cli_contract(source=params["source"])
        elif name == "extract_cli_options":
            result = extract_cli_options(source=params["source"])
        elif name == "generate_usage_table":
            result = generate_usage_table(source=params["source"])
        elif name == "check_flag_consistency":
            result = check_flag_consistency(source=params["source"])
        elif name == "audit_cli_batch":
            result = audit_cli_batch(files=params["files"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Argparse CLI Contract QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
