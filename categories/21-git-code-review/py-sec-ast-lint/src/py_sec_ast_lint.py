"""Python AST Safe-Coding Hygiene Linter (py-sec-ast-lint).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Bare except and silent exception-handler checker
- Mutable default argument and wildcard star-import detector
- Production assert and shadowed-builtin checks
- Weak hash (md5/sha1) and dynamic-call hygiene hints
"""

from __future__ import annotations

import argparse
import ast
import json
from typing import Any

PLUGIN_ID = "superai-py-sec-ast-lint"

_WEAK_HASHES = frozenset({"md5", "sha1"})
_SHADOW_BUILTINS = frozenset({"id", "list", "dict", "set", "str", "int", "type", "input", "object", "format"})


def _parse_source(source: str, filename: str = "<input>") -> ast.Module:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("'source' must be a non-empty Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in '{filename}' at line {exc.lineno}: {exc.msg}") from exc


def _dotted(expr: ast.expr) -> str:
    parts: list[str] = []
    cur: ast.expr = expr
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def check_exception_hygiene(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Check Python source for bare except handlers and silent exception swallowing."""
    tree = _parse_source(source, filename=filename)
    findings: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        is_pass = len(node.body) == 1 and isinstance(node.body[0], ast.Pass)
        if node.type is None:
            findings.append(
                {
                    "line": node.lineno,
                    "rule": "bare_except",
                    "severity": "error",
                    "detail": "Bare except catches system exits and interrupts; specify concrete exceptions.",
                }
            )
        elif is_pass:
            findings.append(
                {
                    "line": node.lineno,
                    "rule": "silent_except_handler",
                    "severity": "warning",
                    "detail": "Exception handler silently discards errors with pass.",
                }
            )
        elif isinstance(node.type, ast.Name) and node.type.id == "BaseException":
            findings.append(
                {
                    "line": node.lineno,
                    "rule": "broad_base_exception",
                    "severity": "warning",
                    "detail": "Avoid catching BaseException directly unless re-raising.",
                }
            )

    findings.sort(key=lambda item: (item["line"], item["rule"]))
    return {
        "filename": filename,
        "finding_count": len(findings),
        "findings": findings,
    }


def check_weak_crypto_hints(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Detect weak hash algorithm calls (md5/sha1) and non-crypto randomness hints."""
    tree = _parse_source(source, filename=filename)
    findings: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _dotted(node.func)
        if name in {"hashlib.md5", "hashlib.sha1"}:
            findings.append(
                {
                    "line": node.lineno,
                    "rule": "weak_hash_algorithm",
                    "severity": "warning",
                    "detail": f"'{name}' is collision-weak; prefer hashlib.sha256 or blake2b.",
                }
            )
        elif name == "hashlib.new" and node.args and isinstance(node.args[0], ast.Constant):
            algo = str(node.args[0].value).lower()
            if algo in _WEAK_HASHES:
                findings.append(
                    {
                        "line": node.lineno,
                        "rule": "weak_hash_algorithm",
                        "severity": "warning",
                        "detail": f"hashlib.new('{algo}') uses a legacy weak hash; prefer sha256.",
                    }
                )
        elif name in {"random.random", "random.randint", "random.choice"}:
            findings.append(
                {
                    "line": node.lineno,
                    "rule": "non_crypto_prng_hint",
                    "severity": "info",
                    "detail": f"'{name}' is predictable; use the secrets module for tokens or nonces.",
                }
            )

    findings.sort(key=lambda item: (item["line"], item["rule"]))
    return {
        "filename": filename,
        "finding_count": len(findings),
        "findings": findings,
    }


def lint_safe_coding(
    source: str,
    filename: str = "<input>",
    is_test_file: bool = False,
) -> dict[str, Any]:
    """Run comprehensive safe-coding AST checks and calculate a 0..100 score."""
    tree = _parse_source(source, filename=filename)
    findings: list[dict[str, Any]] = []
    findings.extend(check_exception_hygiene(source, filename=filename)["findings"])
    findings.extend(check_weak_crypto_hints(source, filename=filename)["findings"])

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if any(alias.name == "*" for alias in node.names):
                findings.append(
                    {
                        "line": node.lineno,
                        "rule": "wildcard_import",
                        "severity": "warning",
                        "detail": f"Wildcard import from '{node.module or ''}' obscures namespace symbols.",
                    }
                )
        elif isinstance(node, ast.Assert) and not is_test_file:
            findings.append(
                {
                    "line": node.lineno,
                    "rule": "production_assert",
                    "severity": "info",
                    "detail": "assert statements are stripped under python -O; raise ValueError for runtime guards.",
                }
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
            for dval in defaults:
                if isinstance(dval, (ast.List, ast.Dict, ast.Set)):
                    findings.append(
                        {
                            "line": node.lineno,
                            "rule": "mutable_default_arg",
                            "severity": "error",
                            "detail": f"Function '{node.name}' uses mutable default ({type(dval).__name__}).",
                        }
                    )
            for arg in list(node.args.args) + list(node.args.kwonlyargs):
                if arg.arg in _SHADOW_BUILTINS:
                    findings.append(
                        {
                            "line": node.lineno,
                            "rule": "shadowed_builtin",
                            "severity": "info",
                            "detail": f"Parameter '{arg.arg}' in '{node.name}' shadows a Python builtin.",
                        }
                    )

    findings.sort(key=lambda item: ({"error": 0, "warning": 1, "info": 2}.get(item["severity"], 3), item["line"]))
    err_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    info_count = sum(1 for f in findings if f["severity"] == "info")
    score = max(0, 100 - err_count * 25 - warn_count * 10 - info_count * 3)

    return {
        "filename": filename,
        "passed": err_count == 0,
        "score": score,
        "error_count": err_count,
        "warning_count": warn_count,
        "info_count": info_count,
        "findings": findings,
    }


def render_safe_coding_report(
    source: str,
    filename: str = "<input>",
    is_test_file: bool = False,
) -> dict[str, Any]:
    """Render a Markdown safe-coding lint summary."""
    res = lint_safe_coding(source, filename=filename, is_test_file=is_test_file)
    status = "PASS" if res["passed"] else "FAIL"
    lines = [
        f"## Python Safe-Coding Audit: `{filename}` — `{status}`",
        "",
        f"- **Score**: `{res['score']}/100` | Errors: {res['error_count']} | Warnings: {res['warning_count']} | Info: {res['info_count']}",
    ]
    if res["findings"]:
        lines.extend(["", "### Findings"])
        for f in res["findings"]:
            lines.append(f"- [{f['severity'].upper()}] L{f['line']} (`{f['rule']}`): {f['detail']}")
    return {
        "audit": res,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_safe_coding",
        "description": "Run safe-coding AST checks and return severity-ranked findings and score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "is_test_file": {"type": "boolean", "default": False},
            },
            "required": ["source"],
        },
    },
    {
        "name": "check_exception_hygiene",
        "description": "Check bare except handlers and silent pass exception blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "check_weak_crypto_hints",
        "description": "Detect legacy weak hash calls (md5/sha1) and non-crypto randomness hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_safe_coding_report",
        "description": "Render a Markdown safe-coding AST audit report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string", "default": "<input>"},
                "is_test_file": {"type": "boolean", "default": False},
            },
            "required": ["source"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    filename = str(args.get("filename", "<input>"))
    if name == "lint_safe_coding":
        return lint_safe_coding(
            source=args["source"],
            filename=filename,
            is_test_file=bool(args.get("is_test_file", False)),
        )
    if name == "check_exception_hygiene":
        return check_exception_hygiene(source=args["source"], filename=filename)
    if name == "check_weak_crypto_hints":
        return check_weak_crypto_hints(source=args["source"], filename=filename)
    if name == "render_safe_coding_report":
        return render_safe_coding_report(
            source=args["source"],
            filename=filename,
            is_test_file=bool(args.get("is_test_file", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python AST Safe-Coding Hygiene Linter MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
