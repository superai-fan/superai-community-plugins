"""Pure-stdlib CSS custom-property (--*) design-token dependency graph auditor."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-var-token-lab"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_VAR_CALL_RE = re.compile(r"var\(\s*(--[A-Za-z0-9_\-]+)\s*(?:,\s*([^)]+))?\)")
_DEF_RE = re.compile(r"^\s*(--[A-Za-z0-9_\-]+)\s*:\s*(.+?)\s*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_css_tokens",
        "description": "Extract CSS custom property (--*) declarations and var() references grouped by selector scope.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_token_graph",
        "description": "Audit CSS custom-property graph for circular var() references, undefined/unused tokens, and missing fallbacks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "check_theme_parity",
        "description": "Compare token definitions across two CSS theme scopes (e.g. light vs dark).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "light_selector": {"type": "string"},
                "dark_selector": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "resolve_token_value",
        "description": "Resolve a CSS custom property value through chained var() references with cycle detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "token": {"type": "string"},
                "scope": {"type": "string"},
            },
            "required": ["css", "token"],
        },
    },
    {
        "name": "export_tokens_json",
        "description": "Export defined CSS custom properties from a selector scope into a JSON dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "scope": {"type": "string"},
            },
            "required": ["css"],
        },
    },
]


def _read_balanced(text: str, start: int) -> tuple[str, int]:
    depth = 0
    quote: str | None = None
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
        i += 1
    raise ValueError("Unclosed '{' in CSS stylesheet")


def _parse_scopes(css: str) -> tuple[dict[str, dict[str, str]], list[dict[str, Any]]]:
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    cleaned = _COMMENT_RE.sub("", css)
    scopes: dict[str, dict[str, str]] = defaultdict(dict)
    usages: list[dict[str, Any]] = []

    def _walk(block_text: str) -> None:
        i = 0
        n = len(block_text)
        while i < n:
            bo = block_text.find("{", i)
            if bo == -1:
                break
            sel = block_text[i:bo].strip()
            body, i = _read_balanced(block_text, bo)
            if sel.startswith("@"):
                _walk(body)
                continue
            for stmt in body.split(";"):
                if ":" not in stmt:
                    continue
                m = _DEF_RE.match(stmt)
                if m:
                    name, val = m.group(1), m.group(2).strip()
                    scopes[sel][name] = val
                    for ref, fb in _VAR_CALL_RE.findall(val):
                        usages.append({"scope": sel, "owner": name, "token": ref, "has_fallback": bool(fb)})
                else:
                    prop, val = stmt.split(":", 1)
                    for ref, fb in _VAR_CALL_RE.findall(val):
                        usages.append({"scope": sel, "owner": prop.strip().lower(), "token": ref, "has_fallback": bool(fb)})

    _walk(cleaned)
    return dict(scopes), usages


def extract_css_tokens(css: str) -> dict[str, Any]:
    """Extract custom property definitions and var() references."""
    scopes, usages = _parse_scopes(css)
    all_defs = sorted({k for mapping in scopes.values() for k in mapping})
    return {
        "scope_count": len(scopes),
        "defined_token_count": len(all_defs),
        "usage_count": len(usages),
        "scopes": scopes,
        "usages": usages,
    }


def _find_cycles(edges: dict[str, set[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()
    state: dict[str, int] = {}
    stack: list[str] = []

    def _dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in sorted(edges.get(node, ())):
            if state.get(nxt, 0) == 1:
                idx = stack.index(nxt)
                cyc = stack[idx:] + [nxt]
                sig = tuple(sorted(set(cyc)))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(cyc)
            elif state.get(nxt, 0) == 0 and nxt in edges:
                _dfs(nxt)
        stack.pop()
        state[node] = 2

    for node in sorted(edges):
        if state.get(node, 0) == 0:
            _dfs(node)
    return cycles


def audit_token_graph(css: str) -> dict[str, Any]:
    """Detect circular var() references, undefined/unused tokens, and missing fallbacks."""
    scopes, usages = _parse_scopes(css)
    defined = {k for mapping in scopes.values() for k in mapping}
    used = {u["token"] for u in usages}

    edges: dict[str, set[str]] = defaultdict(set)
    for mapping in scopes.values():
        for name, val in mapping.items():
            for ref, _ in _VAR_CALL_RE.findall(val):
                edges[name].add(ref)

    cycles = _find_cycles(edges)
    undefined = sorted(used - defined)
    unused = sorted(defined - used)
    missing_fallbacks = sorted({u["token"] for u in usages if not u["has_fallback"] and u["token"] in undefined})

    penalty = len(cycles) * 25 + len(undefined) * 15 + min(20, len(unused) * 4)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "defined_count": len(defined),
        "used_count": len(used),
        "cycles": cycles,
        "undefined_tokens": undefined,
        "unused_tokens": unused,
        "missing_fallback_tokens": missing_fallbacks,
        "score": score,
        "grade": grade,
    }


def check_theme_parity(
    css: str,
    light_selector: str = ":root",
    dark_selector: str = ".dark",
) -> dict[str, Any]:
    """Compare custom properties between light and dark theme scopes."""
    scopes, _ = _parse_scopes(css)
    light_tokens = set(scopes.get(light_selector, {}))
    dark_tokens = set(scopes.get(dark_selector, {}))
    missing_in_dark = sorted(light_tokens - dark_tokens)
    missing_in_light = sorted(dark_tokens - light_tokens)
    shared = sorted(light_tokens & dark_tokens)
    total = len(light_tokens | dark_tokens)
    parity_pct = round((len(shared) / total) * 100.0, 2) if total else 100.0
    return {
        "light_selector": light_selector,
        "dark_selector": dark_selector,
        "shared_count": len(shared),
        "missing_in_dark": missing_in_dark,
        "missing_in_light": missing_in_light,
        "parity_pct": parity_pct,
    }


def resolve_token_value(css: str, token: str, scope: str = ":root") -> dict[str, Any]:
    """Resolve chained var() references for a single CSS token."""
    if not token.startswith("--"):
        raise ValueError("token must start with '--'")
    scopes, _ = _parse_scopes(css)
    merged: dict[str, str] = {}
    for k, m in scopes.items():
        if k == ":root":
            merged.update(m)
    if scope != ":root" and scope in scopes:
        merged.update(scopes[scope])

    if token not in merged:
        return {"token": token, "found": False, "resolved": None, "cycle": False, "chain": []}

    chain = [token]
    seen = {token}
    current = merged[token]
    for _ in range(16):
        match = _VAR_CALL_RE.search(current)
        if not match:
            return {"token": token, "found": True, "resolved": current, "cycle": False, "chain": chain}
        ref, fallback = match.group(1), match.group(2)
        if ref in seen:
            return {"token": token, "found": True, "resolved": None, "cycle": True, "chain": chain + [ref]}
        if ref in merged:
            seen.add(ref)
            chain.append(ref)
            current = _VAR_CALL_RE.sub(merged[ref], current, count=1)
        elif fallback is not None:
            current = _VAR_CALL_RE.sub(fallback.strip(), current, count=1)
        else:
            return {"token": token, "found": False, "resolved": current, "cycle": False, "chain": chain}
    return {"token": token, "found": True, "resolved": current, "cycle": True, "chain": chain}


def export_tokens_json(css: str, scope: str = ":root") -> dict[str, Any]:
    """Export CSS custom properties from a scope as JSON."""
    scopes, _ = _parse_scopes(css)
    tokens = scopes.get(scope, {})
    return {
        "scope": scope,
        "token_count": len(tokens),
        "tokens": tokens,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_css_tokens":
            res = extract_css_tokens(args["css"])
        elif tool_name == "audit_token_graph":
            res = audit_token_graph(args["css"])
        elif tool_name == "check_theme_parity":
            res = check_theme_parity(
                args["css"],
                light_selector=str(args.get("light_selector", ":root")),
                dark_selector=str(args.get("dark_selector", ".dark")),
            )
        elif tool_name == "resolve_token_value":
            res = resolve_token_value(args["css"], args["token"], scope=str(args.get("scope", ":root")))
        elif tool_name == "export_tokens_json":
            res = export_tokens_json(args["css"], scope=str(args.get("scope", ":root")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline CSS design token graph auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
