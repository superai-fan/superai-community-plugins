"""Pure-stdlib multi-format prompt-template static linter."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-prompt-template-qa"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")
_MUSTACHE_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_DOLLAR_BRACED_RE = re.compile(r"\$\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}")
_DOLLAR_RE = re.compile(r"(?<!\$)\$(?!\{)([A-Za-z_][A-Za-z0-9_]*)")
_SINGLE_BRACE_RE = re.compile(r"(?<![{$])\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})")

_UNTRUSTED_VAR_HINTS: tuple[str, ...] = (
    "user", "query", "input", "prompt", "doc", "document", "context", "chunk",
    "content", "body", "message", "text", "payload", "snippet", "email", "comment",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_template",
        "description": "Lint a prompt template across braces, syntax mixing, variable parity, escaping, duplicates, and budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "declared_vars": {"type": "array", "items": {"type": "string"}},
                "token_budget": {"type": "integer"},
                "sample_var_tokens": {"type": "object"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "extract_variables",
        "description": "Extract placeholders grouped by {var}, {{var}}, $var, and ${var} syntax families.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "check_brace_balance",
        "description": "Verify brace, double-brace, and markdown fence balance inside a prompt template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "estimate_template_budget",
        "description": "Estimate static and projected filled token budget for a prompt template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "sample_var_tokens": {"type": "object"},
                "default_var_tokens": {"type": "integer"},
                "token_budget": {"type": "integer"},
            },
            "required": ["template"],
        },
    },
]


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def extract_variables(template: str) -> dict[str, Any]:
    """Extract placeholders grouped by syntax family and detect mixed conventions."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    mustache = sorted(set(_MUSTACHE_RE.findall(template)))
    dollar_braced = sorted(set(_DOLLAR_BRACED_RE.findall(template)))
    dollar = sorted(set(_DOLLAR_RE.findall(template)))
    # Remove mustache and dollar-braced spans before scanning single braces.
    masked = _MUSTACHE_RE.sub(" ", template)
    masked = _DOLLAR_BRACED_RE.sub(" ", masked)
    single_brace = sorted(set(_SINGLE_BRACE_RE.findall(masked)))

    by_syntax: dict[str, list[str]] = {}
    if mustache:
        by_syntax["mustache"] = mustache
    if single_brace:
        by_syntax["single_brace"] = single_brace
    if dollar:
        by_syntax["dollar"] = dollar
    if dollar_braced:
        by_syntax["dollar_braced"] = dollar_braced

    all_vars = sorted(set(mustache) | set(single_brace) | set(dollar) | set(dollar_braced))
    return {
        "variables": all_vars,
        "variable_count": len(all_vars),
        "syntax_families": sorted(by_syntax.keys()),
        "mixed_syntax": len(by_syntax) > 1,
        "by_syntax": by_syntax,
    }


def check_brace_balance(template: str) -> dict[str, Any]:
    """Check single/double curly brace balance and markdown triple-backtick fences."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    errors: list[dict[str, Any]] = []
    stack: list[tuple[str, int]] = []
    i = 0
    n = len(template)

    while i < n:
        ch = template[i]
        if ch == "{":
            if i + 1 < n and template[i + 1] == "{":
                stack.append(("{{", i))
                i += 2
                continue
            stack.append(("{", i))
        elif ch == "}":
            if i + 1 < n and template[i + 1] == "}" and stack and stack[-1][0] == "{{":
                stack.pop()
                i += 2
                continue
            if stack and stack[-1][0] == "{":
                stack.pop()
            else:
                errors.append({"code": "unmatched_close_brace", "offset": i, "message": f"Unmatched closing brace at offset {i}."})
        i += 1

    for token, pos in stack:
        errors.append({"code": "unclosed_open_brace", "offset": pos, "message": f"Unclosed '{token}' opened at offset {pos}."})

    fence_count = len(re.findall(r"(?m)^\s*```", template))
    if fence_count % 2 == 1:
        errors.append({"code": "unclosed_code_fence", "offset": template.rfind("```"), "message": "Unbalanced markdown triple-backtick fence count."})

    return {
        "balanced": len(errors) == 0,
        "fence_count": fence_count,
        "error_count": len(errors),
        "errors": errors,
    }


def _find_unescaped_slots(template: str, variables: list[str]) -> list[str]:
    flagged: list[str] = []
    for var in variables:
        low = var.lower()
        if not any(h in low for h in _UNTRUSTED_VAR_HINTS):
            continue
        # Check if any occurrence appears wrapped inside XML tags, quotes, or fences.
        escaped_re = re.compile(
            rf"(?:<[A-Za-z_][A-Za-z0-9_-]*>[^<]*|```[^`]*|\"\"\"[^\"]*)\b{re.escape(var)}\b",
            re.DOTALL,
        )
        if not escaped_re.search(template):
            flagged.append(var)
    return flagged


def _find_duplicate_instructions(template: str) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    originals: dict[str, str] = {}
    for line in template.splitlines():
        stripped = line.strip()
        if len(stripped) < 16 or stripped.startswith("```"):
            continue
        norm = re.sub(r"\s+", " ", stripped.lower()).rstrip(".!?。！？")
        counts[norm] += 1
        originals.setdefault(norm, stripped)
    return [
        {"line": originals[k], "count": c}
        for k, c in counts.items()
        if c >= 2
    ]


def estimate_template_budget(
    template: str,
    sample_var_tokens: dict[str, int] | None = None,
    default_var_tokens: int = 80,
    token_budget: int = 2000,
) -> dict[str, Any]:
    """Estimate static and filled token budget for a prompt template."""
    if token_budget < 1:
        raise ValueError("token_budget must be >= 1")
    if default_var_tokens < 0:
        raise ValueError("default_var_tokens must be >= 0")
    vars_info = extract_variables(template)
    static_tokens = _est_tokens(template)
    sample_map = sample_var_tokens if isinstance(sample_var_tokens, dict) else {}
    var_breakdown: dict[str, int] = {}
    dynamic_total = 0
    for v in vars_info["variables"]:
        est = max(0, int(sample_map.get(v, default_var_tokens)))
        var_breakdown[v] = est
        dynamic_total += est
    projected = static_tokens + dynamic_total
    return {
        "static_tokens": static_tokens,
        "dynamic_tokens": dynamic_total,
        "projected_total_tokens": projected,
        "token_budget": token_budget,
        "within_budget": projected <= token_budget,
        "headroom_tokens": token_budget - projected,
        "variable_tokens": var_breakdown,
    }


def lint_template(
    template: str,
    declared_vars: list[str] | None = None,
    token_budget: int = 2000,
    sample_var_tokens: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Run full static QA across braces, syntax mixing, variable parity, escaping, duplicates, and budget."""
    if not isinstance(template, str) or not template.strip():
        raise ValueError("template must be a non-empty string")
    brace_res = check_brace_balance(template)
    vars_res = extract_variables(template)
    budget_res = estimate_template_budget(template, sample_var_tokens=sample_var_tokens, token_budget=token_budget)
    dups = _find_duplicate_instructions(template)
    unescaped = _find_unescaped_slots(template, vars_res["variables"])

    issues: list[dict[str, str]] = []
    score = 100

    for err in brace_res["errors"]:
        issues.append({"severity": "error", "code": err["code"], "message": err["message"]})
        score -= 25

    if vars_res["mixed_syntax"]:
        issues.append({"severity": "warning", "code": "mixed_placeholder_syntax", "message": f"Template mixes placeholder styles: {vars_res['syntax_families']}"})
        score -= 10

    missing_declared: list[str] = []
    unused_declared: list[str] = []
    if declared_vars is not None:
        if not isinstance(declared_vars, list):
            raise ValueError("declared_vars must be a list of strings")
        used_set = set(vars_res["variables"])
        decl_set = {str(v) for v in declared_vars}
        missing_declared = sorted(used_set - decl_set)
        unused_declared = sorted(decl_set - used_set)
        if missing_declared:
            issues.append({"severity": "error", "code": "undeclared_variable", "message": f"Template uses undeclared variable(s): {missing_declared}"})
            score -= min(30, 12 * len(missing_declared))
        if unused_declared:
            issues.append({"severity": "warning", "code": "unused_declared_variable", "message": f"Declared variable(s) unused in template: {unused_declared}"})
            score -= min(15, 5 * len(unused_declared))

    if unescaped:
        issues.append({"severity": "warning", "code": "unescaped_input_slot", "message": f"Dynamic input slot(s) lack explicit XML/fence delimiters: {unescaped}"})
        score -= min(20, 7 * len(unescaped))

    if dups:
        issues.append({"severity": "warning", "code": "duplicate_instruction", "message": f"Found {len(dups)} repeated instruction line(s)."})
        score -= min(15, 5 * len(dups))

    if not budget_res["within_budget"]:
        issues.append({"severity": "warning", "code": "budget_exceeded", "message": f"Projected tokens ({budget_res['projected_total_tokens']}) exceed budget ({token_budget})."})
        score -= 10

    score = max(0, score)
    has_err = any(i["severity"] == "error" for i in issues)
    verdict = "fail" if has_err else ("warn" if issues else "pass")
    return {
        "verdict": verdict,
        "score": score,
        "braces": brace_res,
        "variables": vars_res,
        "missing_declared": missing_declared,
        "unused_declared": unused_declared,
        "unescaped_slots": unescaped,
        "duplicate_instructions": dups,
        "budget": budget_res,
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_template":
            result = lint_template(
                template=args["template"],
                declared_vars=args.get("declared_vars"),
                token_budget=int(args.get("token_budget", 2000)),
                sample_var_tokens=args.get("sample_var_tokens"),
            )
        elif tool_name == "extract_variables":
            result = extract_variables(args["template"])
        elif tool_name == "check_brace_balance":
            result = check_brace_balance(args["template"])
        elif tool_name == "estimate_template_budget":
            result = estimate_template_budget(
                template=args["template"],
                sample_var_tokens=args.get("sample_var_tokens"),
                default_var_tokens=int(args.get("default_var_tokens", 80)),
                token_budget=int(args.get("token_budget", 2000)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-format prompt-template static linter")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
