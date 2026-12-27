"""Pure-stdlib CSS custom property cycle, undefined-token, and fallback auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-var-fallback"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_css_vars",
        "description": "Audit CSS custom properties for circular references, undefined tokens, unused vars, and missing fallbacks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "external_tokens": {"type": "array", "items": {"type": "string"}},
                "require_fallback_for_undefined": {"type": "boolean", "default": True},
                "flag_missing_fallbacks": {"type": "boolean", "default": True},
            },
            "required": ["css"],
        },
    },
    {
        "name": "build_var_graph",
        "description": "Build a dependency graph of CSS custom property definitions and var() references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "resolve_var_value",
        "description": "Safely resolve a CSS custom property value through var(--x, fallback) chains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "token": {"type": "string", "description": "Custom property name, e.g. --card-bg."},
                "max_depth": {"type": "integer", "default": 16},
            },
            "required": ["css", "token"],
        },
    },
    {
        "name": "inject_safe_fallbacks",
        "description": "Inject provided fallback defaults into bare var(--token) references missing a fallback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "defaults": {"type": "object", "description": "Mapping of token name to fallback CSS value."},
            },
            "required": ["css", "defaults"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _extract_var_calls(expr: str) -> list[dict[str, Any]]:
    """Parse balanced var(--name[, fallback]) calls including nested fallbacks."""
    calls: list[dict[str, Any]] = []
    idx = 0
    length = len(expr)
    while idx < length:
        found = expr.find("var(", idx)
        if found == -1:
            break
        start_inner = found + 4
        depth = 1
        pos = start_inner
        comma_pos = -1
        while pos < length and depth > 0:
            ch = expr[pos]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 1 and comma_pos == -1:
                comma_pos = pos
            pos += 1
        if depth != 0:
            break
        end_inner = pos - 1
        if comma_pos != -1:
            name = expr[start_inner:comma_pos].strip()
            fallback = expr[comma_pos + 1 : end_inner].strip()
            has_fallback = True
        else:
            name = expr[start_inner:end_inner].strip()
            fallback = None
            has_fallback = False
        if name.startswith("--"):
            calls.append({
                "name": name,
                "has_fallback": has_fallback,
                "fallback": fallback,
                "span": (found, pos),
            })
            if fallback:
                calls.extend(_extract_var_calls(fallback))
        idx = pos
    return calls


def _extract_definitions_and_usages(css: str) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    cleaned = _strip_comments(css)
    definitions: dict[str, list[str]] = {}
    usages: list[dict[str, Any]] = []

    for match in re.finditer(r"(--[a-zA-Z0-9_-]+)\s*[:]\s*([^;{}]+)", cleaned):
        name = match.group(1).strip()
        value = match.group(2).strip()
        definitions.setdefault(name, []).append(value)
        for call in _extract_var_calls(value):
            usages.append({
                "source": name,
                "target": call["name"],
                "has_fallback": call["has_fallback"],
                "fallback": call["fallback"],
            })

    for match in re.finditer(r"(?<![-a-zA-Z0-9_])([a-zA-Z][a-zA-Z0-9-]*)\s*[:]\s*([^;{}]+)", cleaned):
        prop = match.group(1).strip().lower()
        value = match.group(2).strip()
        for call in _extract_var_calls(value):
            usages.append({
                "source": f"prop:{prop}",
                "target": call["name"],
                "has_fallback": call["has_fallback"],
                "fallback": call["fallback"],
            })
    return definitions, usages


def _find_cycles(adj: dict[str, list[str]]) -> list[list[str]]:
    visited: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def dfs(node: str) -> None:
        visited[node] = 1
        stack.append(node)
        for nxt in adj.get(node, []):
            state = visited.get(nxt, 0)
            if state == 1:
                cut = stack.index(nxt)
                cycle = stack[cut:] + [nxt]
                core = cycle[:-1]
                min_idx = core.index(min(core))
                sig = tuple(core[min_idx:] + core[:min_idx])
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(cycle)
            elif state == 0 and nxt in adj:
                dfs(nxt)
        stack.pop()
        visited[node] = 2

    for node in sorted(adj):
        if visited.get(node, 0) == 0:
            dfs(node)
    return cycles


def _max_chain_depth(adj: dict[str, list[str]], cycle_nodes: set[str]) -> int:
    memo: dict[str, int] = {}

    def depth(node: str, active: set[str]) -> int:
        if node in memo:
            return memo[node]
        if node in active or node not in adj or not adj[node]:
            return 0
        next_active = active | {node}
        best = 0
        for nxt in adj[node]:
            if nxt in cycle_nodes and nxt in next_active:
                continue
            best = max(best, 1 + depth(nxt, next_active))
        memo[node] = best
        return best

    return max((depth(n, set()) for n in adj), default=0)


def build_var_graph(css: str) -> dict[str, Any]:
    """Construct dependency graph metadata for CSS custom properties."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    definitions, usages = _extract_definitions_and_usages(css)
    adj: dict[str, list[str]] = {name: [] for name in sorted(definitions)}
    referenced: set[str] = set()
    for usage in usages:
        target = usage["target"]
        referenced.add(target)
        src = usage["source"]
        if src.startswith("--") and target not in adj[src]:
            adj[src].append(target)
    cycles = _find_cycles(adj)
    cycle_nodes = {n for c in cycles for n in c}
    roots = sorted(n for n, deps in adj.items() if not deps)
    leaves = sorted(n for n in adj if n not in referenced)
    return {
        "defined_count": len(definitions),
        "usage_count": len(usages),
        "adjacency": adj,
        "roots": roots,
        "unused": leaves,
        "cycle_count": len(cycles),
        "cycles": cycles,
        "max_depth": _max_chain_depth(adj, cycle_nodes),
    }


def audit_css_vars(
    css: str,
    external_tokens: list[str] | None = None,
    require_fallback_for_undefined: bool = True,
    flag_missing_fallbacks: bool = True,
) -> dict[str, Any]:
    """Audit CSS custom property graph for cycles, undefined refs, unused vars, and missing fallbacks."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    definitions, usages = _extract_definitions_and_usages(css)
    external = {tok.strip() for tok in (external_tokens or []) if isinstance(tok, str)}
    graph = build_var_graph(css)
    findings: list[dict[str, Any]] = []

    for cycle in graph["cycles"]:
        findings.append({
            "severity": "error",
            "code": "circular_reference",
            "token": cycle[0],
            "cycle": cycle,
            "message": "Circular CSS variable reference: " + " -> ".join(cycle),
        })

    seen_missing_fb: set[tuple[str, str]] = set()
    for usage in usages:
        target = usage["target"]
        source = usage["source"]
        is_defined = target in definitions or target in external
        if not is_defined:
            sev = "error" if (require_fallback_for_undefined and not usage["has_fallback"]) else "warning"
            findings.append({
                "severity": sev,
                "code": "undefined_var",
                "token": target,
                "source": source,
                "has_fallback": usage["has_fallback"],
                "message": (
                    f"Undefined variable {target} referenced by {source}"
                    + (" (with fallback)." if usage["has_fallback"] else " (no fallback!).")
                ),
            })
        elif flag_missing_fallbacks and not usage["has_fallback"]:
            pair = (source, target)
            if pair not in seen_missing_fb:
                seen_missing_fb.add(pair)
                findings.append({
                    "severity": "info",
                    "code": "missing_fallback",
                    "token": target,
                    "source": source,
                    "message": f"Reference var({target}) in {source} has no fallback value.",
                })

    for unused_tok in graph["unused"]:
        findings.append({
            "severity": "info",
            "code": "unused_var",
            "token": unused_tok,
            "message": f"Custom property {unused_tok} is defined but never referenced via var().",
        })

    penalties = {"error": 22, "warning": 10, "info": 2}
    score = max(0, 100 - sum(penalties.get(f["severity"], 0) for f in findings))
    summary = {
        "errors": sum(1 for f in findings if f["severity"] == "error"),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        "info": sum(1 for f in findings if f["severity"] == "info"),
    }
    return {
        "plugin_id": PLUGIN_ID,
        "score": score,
        "passed": summary["errors"] == 0,
        "defined_count": graph["defined_count"],
        "cycle_count": graph["cycle_count"],
        "max_depth": graph["max_depth"],
        "summary": summary,
        "findings": findings,
    }


def resolve_var_value(css: str, token: str, max_depth: int = 16) -> dict[str, Any]:
    """Resolve a CSS custom property value along var() chains with cycle protection."""
    if not isinstance(token, str) or not token.strip().startswith("--"):
        raise ValueError("token must start with '--'.")
    if max_depth < 1 or max_depth > 64:
        raise ValueError("max_depth must be between 1 and 64.")
    definitions, _ = _extract_definitions_and_usages(css)
    tok = token.strip()
    if tok not in definitions:
        return {"token": tok, "resolved": False, "reason": "undefined", "value": None, "trace": [tok]}

    trace: list[str] = []

    def _expand(expr: str, active: set[str], depth: int) -> tuple[str, bool, str]:
        if depth > max_depth:
            return expr, False, "max_depth_exceeded"
        calls = _extract_var_calls(expr)
        # Only replace top-level calls sequentially
        out = expr
        pos = 0
        result_parts: list[str] = []
        length = len(out)
        while pos < length:
            found = out.find("var(", pos)
            if found == -1:
                result_parts.append(out[pos:])
                break
            result_parts.append(out[pos:found])
            start_inner = found + 4
            d_cnt = 1
            cur = start_inner
            comma = -1
            while cur < length and d_cnt > 0:
                if out[cur] == "(":
                    d_cnt += 1
                elif out[cur] == ")":
                    d_cnt -= 1
                elif out[cur] == "," and d_cnt == 1 and comma == -1:
                    comma = cur
                cur += 1
            if d_cnt != 0:
                result_parts.append(out[found:])
                break
            end_inner = cur - 1
            if comma != -1:
                ref_name = out[start_inner:comma].strip()
                fb = out[comma + 1 : end_inner].strip()
            else:
                ref_name = out[start_inner:end_inner].strip()
                fb = None
            if ref_name in active:
                trace.append(ref_name)
                return out, False, "circular_reference"
            if ref_name in definitions:
                trace.append(ref_name)
                sub_val, ok, reason = _expand(definitions[ref_name][-1], active | {ref_name}, depth + 1)
                if not ok:
                    if fb is not None and reason == "undefined":
                        fb_val, fb_ok, fb_reason = _expand(fb, active, depth + 1)
                        if not fb_ok:
                            return fb_val, False, fb_reason
                        result_parts.append(fb_val)
                    else:
                        return sub_val, False, reason
                else:
                    result_parts.append(sub_val)
            elif fb is not None:
                fb_val, fb_ok, fb_reason = _expand(fb, active, depth + 1)
                if not fb_ok:
                    return fb_val, False, fb_reason
                result_parts.append(fb_val)
            else:
                trace.append(ref_name)
                return out, False, "undefined"
            pos = cur
        return "".join(result_parts).strip(), True, "ok"

    trace.append(tok)
    raw = definitions[tok][-1]
    val, ok, reason = _expand(raw, {tok}, 0)
    return {
        "token": tok,
        "raw": raw,
        "resolved": ok,
        "reason": reason,
        "value": val if ok else None,
        "trace": trace,
    }


def inject_safe_fallbacks(css: str, defaults: dict[str, str]) -> dict[str, Any]:
    """Rewrite bare var(--token) calls using provided default fallback values."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    if not isinstance(defaults, dict):
        raise ValueError("defaults must be a JSON object mapping token names to values.")
    clean_defaults = {k.strip(): str(v).strip() for k, v in defaults.items() if str(k).strip().startswith("--")}
    injected = 0

    def _replace_one(match: re.Match[str]) -> str:
        nonlocal injected
        name = match.group(1).strip()
        if name in clean_defaults:
            injected += 1
            return f"var({name}, {clean_defaults[name]})"
        return match.group(0)

    patched = re.sub(r"var\(\s*(--[a-zA-Z0-9_-]+)\s*\)", _replace_one, css)
    return {
        "injected_count": injected,
        "patched_css": patched,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-var-fallback."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_css_vars":
        return audit_css_vars(
            css=args["css"],
            external_tokens=args.get("external_tokens"),
            require_fallback_for_undefined=bool(args.get("require_fallback_for_undefined", True)),
            flag_missing_fallbacks=bool(args.get("flag_missing_fallbacks", True)),
        )
    if name == "build_var_graph":
        return build_var_graph(css=args["css"])
    if name == "resolve_var_value":
        return resolve_var_value(
            css=args["css"],
            token=args["token"],
            max_depth=int(args.get("max_depth", 16)),
        )
    if name == "inject_safe_fallbacks":
        return inject_safe_fallbacks(css=args["css"], defaults=args["defaults"])
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS custom property cycle & fallback auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
