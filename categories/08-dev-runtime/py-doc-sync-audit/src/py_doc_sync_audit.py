"""Pure-stdlib AST-to-Markdown Python code-example sync and signature auditor."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-py-doc-sync-audit"

_FENCE_START_RE = re.compile(r"^```(?:python|py)\s*$", re.IGNORECASE)
_FENCE_END_RE = re.compile(r"^```\s*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_doc_sync",
        "description": "Validate Markdown python code examples for syntax and signature drift against module source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "source": {"type": "string"},
            },
            "required": ["markdown", "source"],
        },
    },
    {
        "name": "extract_python_blocks",
        "description": "Extract fenced python/py code blocks with starting line numbers from Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "check_snippets_syntax",
        "description": "Verify AST parseability of all fenced python snippets in a Markdown document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "extract_module_api",
        "description": "Extract public function signature metadata from Python source via AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_undocumented_apis",
        "description": "List public module functions not referenced inside any Markdown python code block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "source": {"type": "string"},
            },
            "required": ["markdown", "source"],
        },
    },
]


def extract_python_blocks(markdown: str) -> dict[str, Any]:
    """Extract fenced python/py code blocks and starting line numbers from Markdown."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    blocks: list[dict[str, Any]] = []
    in_block = False
    start_ln = 0
    buf: list[str] = []

    for lineno, line in enumerate(markdown.splitlines(), start=1):
        if not in_block:
            if _FENCE_START_RE.match(line.strip()):
                in_block = True
                start_ln = lineno + 1
                buf = []
        else:
            if _FENCE_END_RE.match(line.strip()):
                blocks.append({"index": len(blocks), "start_line": start_ln, "code": "\n".join(buf)})
                in_block = False
                buf = []
            else:
                buf.append(line)

    return {"block_count": len(blocks), "unclosed_fence": in_block, "blocks": blocks}


def check_snippets_syntax(markdown: str) -> dict[str, Any]:
    """Check AST parseability for every fenced python block in Markdown."""
    extracted = extract_python_blocks(markdown)
    errors: list[dict[str, Any]] = []
    valid_count = 0
    for blk in extracted["blocks"]:
        try:
            ast.parse(blk["code"], filename=f"doc_block_{blk['index']}")
            valid_count += 1
        except SyntaxError as exc:
            errors.append({
                "block_index": blk["index"],
                "line": blk["start_line"] + (exc.lineno or 1) - 1,
                "message": str(exc.msg),
            })
    return {
        "block_count": extracted["block_count"],
        "valid_count": valid_count,
        "error_count": len(errors),
        "all_valid": len(errors) == 0 and not extracted["unclosed_fence"],
        "errors": errors,
    }


def extract_module_api(source: str) -> dict[str, Any]:
    """Extract public function signature specs from a Python source string."""
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError in module source at line {exc.lineno}: {exc.msg}") from exc

    apis: dict[str, dict[str, Any]] = {}
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and not stmt.name.startswith("_"):
            args = stmt.args
            pos_names = [a.arg for a in list(args.posonlyargs) + list(args.args)]
            kwonly_names = [a.arg for a in args.kwonlyargs]
            accepts_kw = set(a.arg for a in args.args) | set(kwonly_names)
            apis[stmt.name] = {
                "name": stmt.name,
                "lineno": stmt.lineno,
                "positional": pos_names,
                "kwonly": kwonly_names,
                "accepted_kwargs": sorted(accepts_kw),
                "max_positional": len(pos_names) if args.vararg is None else None,
                "has_vararg": args.vararg is not None,
                "has_kwarg": args.kwarg is not None,
            }
    return {"api_count": len(apis), "apis": apis}


def _call_target_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def find_undocumented_apis(markdown: str, source: str) -> dict[str, Any]:
    """Find public functions in source never referenced inside Markdown python blocks."""
    api = extract_module_api(source)["apis"]
    blocks = extract_python_blocks(markdown)["blocks"]
    refs: set[str] = set()
    for blk in blocks:
        try:
            tree = ast.parse(blk["code"])
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                refs.add(node.id)
            elif isinstance(node, ast.Attribute):
                refs.add(node.attr)
    missing = sorted(name for name in api if name not in refs)
    documented = sorted(name for name in api if name in refs)
    pct = round((len(documented) / len(api)) * 100.0, 2) if api else 100.0
    return {
        "api_count": len(api),
        "documented_apis": documented,
        "undocumented_apis": missing,
        "coverage_pct": pct,
    }


def audit_doc_sync(markdown: str, source: str) -> dict[str, Any]:
    """Verify Markdown python snippets parse cleanly and match real module signatures."""
    extracted = extract_python_blocks(markdown)
    apis = extract_module_api(source)["apis"]
    findings: list[dict[str, Any]] = []
    referenced: set[str] = set()

    if extracted["unclosed_fence"]:
        findings.append({"code": "DS001", "severity": "high", "line": 1, "message": "Unclosed python code fence in Markdown"})

    for blk in extracted["blocks"]:
        try:
            tree = ast.parse(blk["code"])
        except SyntaxError as exc:
            findings.append({
                "code": "DS002",
                "severity": "high",
                "line": blk["start_line"] + (exc.lineno or 1) - 1,
                "message": f"Syntax error in doc block {blk['index']}: {exc.msg}",
            })
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            cname = _call_target_name(node)
            if not cname or cname not in apis:
                continue
            referenced.add(cname)
            sig = apis[cname]
            line_no = blk["start_line"] + node.lineno - 1
            if sig["max_positional"] is not None:
                pos_given = sum(1 for a in node.args if not isinstance(a, ast.Starred))
                if pos_given > sig["max_positional"]:
                    findings.append({
                        "code": "DS003",
                        "severity": "high",
                        "line": line_no,
                        "message": f"Call '{cname}()' passes {pos_given} positional arg(s), max is {sig['max_positional']}",
                    })
            if not sig["has_kwarg"]:
                allowed = set(sig["accepted_kwargs"])
                for kw in node.keywords:
                    if kw.arg is not None and kw.arg not in allowed:
                        findings.append({
                            "code": "DS004",
                            "severity": "high",
                            "line": line_no,
                            "message": f"Call '{cname}()' passes unknown keyword '{kw.arg}'",
                        })

    undoc = sorted(name for name in apis if name not in referenced)
    for name in undoc:
        findings.append({
            "code": "DS005",
            "severity": "low",
            "line": apis[name]["lineno"],
            "message": f"Public function '{name}' is not demonstrated in any doc python block",
        })

    penalty = sum(20 if f["severity"] == "high" else 5 for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "block_count": extracted["block_count"],
        "api_count": len(apis),
        "undocumented_apis": undoc,
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_doc_sync":
            result = audit_doc_sync(payload["markdown"], payload["source"])
        elif name == "extract_python_blocks":
            result = extract_python_blocks(payload["markdown"])
        elif name == "check_snippets_syntax":
            result = check_snippets_syntax(payload["markdown"])
        elif name == "extract_module_api":
            result = extract_module_api(payload["source"])
        elif name == "find_undocumented_apis":
            result = find_undocumented_apis(payload["markdown"], payload["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline AST-to-Markdown doc sync auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
