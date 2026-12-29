"""Pure-stdlib sandboxed Jinja-lite template renderer, linter, and variable extractor."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-template-jinja-lite"
_UNDEFINED = object()

_TOKEN_RE = re.compile(r"(\{\{-?.*?-?\}\}|\{%-?.*?-?%\}|\{#-?.*?-?#\})", re.DOTALL)

_FILTER_DOCS: dict[str, str] = {
    "upper": "Convert string to uppercase.",
    "lower": "Convert string to lowercase.",
    "title": "Convert string to title case.",
    "capitalize": "Capitalize first character.",
    "trim": "Strip leading and trailing whitespace.",
    "default": "Provide fallback value when input is undefined, None, or empty string.",
    "join": "Join list elements with a separator (default ', ').",
    "replace": "Replace substring old with new.",
    "escape": "HTML-escape text safely.",
    "length": "Return length of string, list, or dict.",
    "sort": "Return sorted copy of list.",
    "reverse": "Reverse list or string.",
    "first": "Return first item of sequence.",
    "last": "Return last item of sequence.",
    "round": "Round number to given decimal places (default 0).",
    "truncate": "Truncate text to max length with optional suffix.",
    "indent": "Indent each line by spaces (default 2).",
    "json": "Serialize value as JSON string.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_template",
        "description": "Safely render a Jinja-lite template with variables, filters, if/for blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "context": {"type": "object"},
                "strict_undefined": {"type": "boolean"},
                "autoescape": {"type": "boolean"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "extract_variables",
        "description": "Statically extract root variables, dotted paths, loop vars, and filters from a template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "lint_template",
        "description": "Lint a template for balanced tags, blocked dunder lookups, unknown filters, and undefined vars.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "context": {"type": "object"},
            },
            "required": ["template"],
        },
    },
    {
        "name": "batch_render",
        "description": "Render one template across multiple context dicts with per-item error capture.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "contexts": {"type": "array", "items": {"type": "object"}},
                "strict_undefined": {"type": "boolean"},
                "autoescape": {"type": "boolean"},
            },
            "required": ["template", "contexts"],
        },
    },
    {
        "name": "list_filters",
        "description": "List all built-in safe filter names and descriptions.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


class TemplateError(ValueError):
    """Raised on template syntax, sandbox violation, or undefined-variable error."""


def _split_outside_quotes(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    escaped = False
    for ch in text:
        if quote is not None:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth -= 1
            buf.append(ch)
        elif ch == sep and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if quote is not None:
        raise TemplateError("Unterminated string literal in template expression")
    parts.append("".join(buf).strip())
    return parts


def _parse_literal(token: str) -> tuple[bool, Any]:
    s = token.strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        if len(s) >= 2:
            inner = s[1:-1]
            inner = inner.replace('\\"', '"').replace("\\'", "'").replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")
            return True, inner
    if s in ("true", "True"):
        return True, True
    if s in ("false", "False"):
        return True, False
    if s in ("none", "None", "null"):
        return True, None
    if re.fullmatch(r"-?\d+", s):
        return True, int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return True, float(s)
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return True, []
        items = []
        for raw in _split_outside_quotes(inner, ","):
            ok, val = _parse_literal(raw)
            if not ok:
                return False, None
            items.append(val)
        return True, items
    return False, None


def _lookup_path(expr: str, scope: dict[str, Any]) -> Any:
    raw = expr.strip()
    is_lit, lit_val = _parse_literal(raw)
    if is_lit:
        return lit_val
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_0-9]+|\[\d+\])*", raw):
        raise TemplateError(f"Unsupported expression syntax: {raw!r}")
    parts = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+", raw)
    for part in parts:
        if part.startswith("__") and part.endswith("__"):
            raise TemplateError(f"Sandbox blocked dunder segment {part!r}")
    cur: Any = scope
    for seg in parts:
        if isinstance(cur, dict):
            if seg in cur:
                cur = cur[seg]
            else:
                return _UNDEFINED
        elif isinstance(cur, list) and seg.isdigit():
            idx = int(seg)
            if 0 <= idx < len(cur):
                cur = cur[idx]
            else:
                return _UNDEFINED
        else:
            return _UNDEFINED
    return cur


def _parse_filter_call(raw: str) -> tuple[str, list[str]]:
    s = raw.strip()
    m = re.match(r"^([a-z_][a-z0-9_]*)(?:\((.*)\))?$", s, re.DOTALL)
    if not m:
        raise TemplateError(f"Invalid filter syntax: {raw!r}")
    name = m.group(1)
    args_str = m.group(2)
    if args_str is None or not args_str.strip():
        return name, []
    return name, _split_outside_quotes(args_str, ",")


def _apply_filter(value: Any, name: str, raw_args: list[str], scope: dict[str, Any]) -> Any:
    if name not in _FILTER_DOCS:
        raise TemplateError(f"Unknown filter: {name!r}")
    args = []
    for raw in raw_args:
        res = _lookup_path(raw, scope)
        args.append(None if res is _UNDEFINED else res)
    if name == "default":
        fallback = args[0] if args else ""
        if value is _UNDEFINED or value is None or value == "":
            return fallback
        return value
    if value is _UNDEFINED:
        return _UNDEFINED
    if name == "upper":
        return str(value).upper()
    if name == "lower":
        return str(value).lower()
    if name == "title":
        return str(value).title()
    if name == "capitalize":
        return str(value).capitalize()
    if name == "trim":
        return str(value).strip()
    if name == "join":
        sep = str(args[0]) if args else ", "
        return sep.join(str(x) for x in value) if isinstance(value, list) else str(value)
    if name == "replace":
        if len(args) < 2:
            raise TemplateError("replace filter requires (old, new) arguments")
        return str(value).replace(str(args[0]), str(args[1]))
    if name == "escape":
        return html.escape(str(value), quote=True)
    if name == "length":
        return len(value) if isinstance(value, (str, list, dict)) else 0
    if name == "sort":
        return sorted(value) if isinstance(value, list) else value
    if name == "reverse":
        return value[::-1] if isinstance(value, (list, str)) else value
    if name == "first":
        return value[0] if isinstance(value, (list, str)) and value else ""
    if name == "last":
        return value[-1] if isinstance(value, (list, str)) and value else ""
    if name == "round":
        digits = int(args[0]) if args else 0
        return round(float(value), digits)
    if name == "truncate":
        limit = int(args[0]) if args else 80
        suffix = str(args[1]) if len(args) > 1 else "..."
        txt = str(value)
        return txt if len(txt) <= limit else txt[: max(0, limit - len(suffix))] + suffix
    if name == "indent":
        width = int(args[0]) if args else 2
        pad = " " * max(0, width)
        return "\n".join(pad + ln for ln in str(value).splitlines())
    if name == "json":
        return json.dumps(value, ensure_ascii=False)
    return value


def _resolve_expression(expr: str, scope: dict[str, Any]) -> Any:
    parts = _split_outside_quotes(expr, "|")
    if not parts or not parts[0]:
        raise TemplateError(f"Empty expression: {expr!r}")
    val = _lookup_path(parts[0], scope)
    for fraw in parts[1:]:
        fname, fargs = _parse_filter_call(fraw)
        val = _apply_filter(val, fname, fargs, scope)
    return val


def _check_condition(expr: str, scope: dict[str, Any]) -> bool:
    s = expr.strip()
    if not s:
        raise TemplateError("Empty condition in if/elif block")
    # Split on top-level ' or ' then ' and '
    or_parts = re.split(r"\s+or\s+", s)
    for or_term in or_parts:
        and_parts = re.split(r"\s+and\s+", or_term)
        all_ok = True
        for term in and_parts:
            if not _check_atomic_cond(term.strip(), scope):
                all_ok = False
                break
        if all_ok:
            return True
    return False


def _check_atomic_cond(term: str, scope: dict[str, Any]) -> bool:
    if term.startswith("not "):
        return not _check_atomic_cond(term[4:].strip(), scope)
    for op in (" not in ", " in ", "==", "!=", "<=", ">=", "<", ">"):
        if op in term:
            left_raw, right_raw = term.split(op, 1)
            left = _resolve_expression(left_raw.strip(), scope)
            right = _resolve_expression(right_raw.strip(), scope)
            lv = None if left is _UNDEFINED else left
            rv = None if right is _UNDEFINED else right
            if op == "==":
                return lv == rv
            if op == "!=":
                return lv != rv
            if op == " in ":
                return isinstance(rv, (list, str, dict)) and lv in rv
            if op == " not in ":
                return not (isinstance(rv, (list, str, dict)) and lv in rv)
            if lv is None or rv is None or type(lv) is bool or type(rv) is bool:
                return False
            try:
                if op == "<":
                    return lv < rv
                if op == "<=":
                    return lv <= rv
                if op == ">":
                    return lv > rv
                if op == ">=":
                    return lv >= rv
            except TypeError:
                return False
    val = _resolve_expression(term, scope)
    return bool(val) if val is not _UNDEFINED else False


def _tokenize_template(template: str) -> list[dict[str, Any]]:
    tokens: list[dict[str, Any]] = []
    pos = 0
    for m in _TOKEN_RE.finditer(template):
        if m.start() > pos:
            tokens.append({"kind": "text", "value": template[pos : m.start()]})
        raw = m.group(1)
        trim_left = raw[2:3] == "-"
        trim_right = raw[-3:-2] == "-"
        if trim_left and tokens and tokens[-1]["kind"] == "text":
            tokens[-1]["value"] = tokens[-1]["value"].rstrip(" \t\r\n")
        if raw.startswith("{#"):
            tokens.append({"kind": "comment", "trim_right": trim_right})
        elif raw.startswith("{{"):
            inner = raw[3 if trim_left else 2 : -3 if trim_right else -2].strip()
            tokens.append({"kind": "var", "expr": inner, "trim_right": trim_right})
        else:
            inner = raw[3 if trim_left else 2 : -3 if trim_right else -2].strip()
            tokens.append({"kind": "tag", "expr": inner, "trim_right": trim_right})
        pos = m.end()
    if pos < len(template):
        tokens.append({"kind": "text", "value": template[pos:]})

    # Apply trim_right flags
    for idx in range(len(tokens) - 1):
        if tokens[idx].get("trim_right") and tokens[idx + 1]["kind"] == "text":
            tokens[idx + 1]["value"] = tokens[idx + 1]["value"].lstrip(" \t\r\n")
    return tokens


def _parse_nodes(tokens: list[dict[str, Any]], start: int = 0, stop_tags: set[str] | None = None) -> tuple[list[dict[str, Any]], int, str | None]:
    nodes: list[dict[str, Any]] = []
    i = start
    while i < len(tokens):
        tok = tokens[i]
        kind = tok["kind"]
        if kind == "comment":
            i += 1
            continue
        if kind == "text":
            if tok["value"]:
                nodes.append({"kind": "text", "value": tok["value"]})
            i += 1
            continue
        if kind == "var":
            nodes.append({"kind": "var", "expr": tok["expr"]})
            i += 1
            continue
        expr = tok["expr"]
        head = expr.split(None, 1)[0] if expr else ""
        if stop_tags and head in stop_tags:
            return nodes, i + 1, expr
        if head == "if":
            cond = expr[2:].strip()
            branches: list[tuple[str | None, list[dict[str, Any]]]] = []
            body, i, end_expr = _parse_nodes(tokens, i + 1, {"elif", "else", "endif"})
            branches.append((cond, body))
            while end_expr and end_expr.startswith("elif "):
                econd = end_expr[4:].strip()
                ebody, i, end_expr = _parse_nodes(tokens, i, {"elif", "else", "endif"})
                branches.append((econd, ebody))
            if end_expr and end_expr.split(None, 1)[0] == "else":
                else_body, i, end_expr = _parse_nodes(tokens, i, {"endif"})
                branches.append((None, else_body))
            if not end_expr or end_expr.split(None, 1)[0] != "endif":
                raise TemplateError("Unclosed {% if %} block; expected {% endif %}")
            nodes.append({"kind": "if", "branches": branches})
            continue
        if head == "for":
            m = re.match(r"^for\s+([A-Za-z_][A-Za-z0-9_]*(?:\s*,\s*[A-Za-z_][A-Za-z0-9_]*)?)\s+in\s+(.+)$", expr)
            if not m:
                raise TemplateError(f"Invalid for-loop header: {expr!r}")
            vars_list = [v.strip() for v in m.group(1).split(",")]
            iter_expr = m.group(2).strip()
            body, i, end_expr = _parse_nodes(tokens, i + 1, {"else", "endfor"})
            else_body: list[dict[str, Any]] = []
            if end_expr and end_expr.split(None, 1)[0] == "else":
                else_body, i, end_expr = _parse_nodes(tokens, i, {"endfor"})
            if not end_expr or end_expr.split(None, 1)[0] != "endfor":
                raise TemplateError("Unclosed {% for %} block; expected {% endfor %}")
            nodes.append({"kind": "for", "targets": vars_list, "iter_expr": iter_expr, "body": body, "else_body": else_body})
            continue
        raise TemplateError(f"Unexpected template tag: {expr!r}")
    if stop_tags:
        return nodes, i, None
    return nodes, i, None


def _render_nodes(
    nodes: list[dict[str, Any]],
    scope: dict[str, Any],
    strict_undefined: bool,
    autoescape: bool,
    undefined_hits: list[str],
) -> str:
    chunks: list[str] = []
    for node in nodes:
        kind = node["kind"]
        if kind == "text":
            chunks.append(node["value"])
        elif kind == "var":
            val = _resolve_expression(node["expr"], scope)
            if val is _UNDEFINED:
                undefined_hits.append(node["expr"])
                if strict_undefined:
                    raise TemplateError(f"Undefined template variable: {node['expr']!r}")
                chunks.append("")
            else:
                text = "" if val is None else str(val)
                if autoescape and "| escape" not in node["expr"] and "|escape" not in node["expr"] and "| json" not in node["expr"]:
                    text = html.escape(text, quote=True)
                chunks.append(text)
        elif kind == "if":
            for cond, body in node["branches"]:
                if cond is None or _check_condition(cond, scope):
                    chunks.append(_render_nodes(body, scope, strict_undefined, autoescape, undefined_hits))
                    break
        elif kind == "for":
            seq = _resolve_expression(node["iter_expr"], scope)
            if isinstance(seq, dict):
                seq = list(seq.items())
            if not isinstance(seq, list) or not seq:
                chunks.append(_render_nodes(node["else_body"], scope, strict_undefined, autoescape, undefined_hits))
                continue
            total = len(seq)
            for idx, item in enumerate(seq):
                child = dict(scope)
                child["loop"] = {
                    "index": idx + 1,
                    "index0": idx,
                    "first": idx == 0,
                    "last": idx == total - 1,
                    "length": total,
                }
                targets = node["targets"]
                if len(targets) == 1:
                    child[targets[0]] = item
                elif isinstance(item, (list, tuple)) and len(item) == len(targets):
                    for tname, tval in zip(targets, item):
                        child[tname] = tval
                else:
                    raise TemplateError(f"Cannot unpack loop item into {targets}")
                chunks.append(_render_nodes(node["body"], child, strict_undefined, autoescape, undefined_hits))
    return "".join(chunks)


def render_template(
    template: str,
    context: dict[str, Any] | None = None,
    strict_undefined: bool = False,
    autoescape: bool = False,
) -> dict[str, Any]:
    """Render a Jinja-lite template safely with the provided context."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    ctx = context if context is not None else {}
    if not isinstance(ctx, dict):
        raise ValueError("context must be an object")
    tokens = _tokenize_template(template)
    ast, _, _ = _parse_nodes(tokens)
    undef: list[str] = []
    rendered = _render_nodes(ast, ctx, strict_undefined=strict_undefined, autoescape=autoescape, undefined_hits=undef)
    return {"rendered": rendered, "undefined_used": sorted(set(undef))}


def extract_variables(template: str) -> dict[str, Any]:
    """Statically extract variables, dotted paths, loop locals, and filters from a template."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    tokens = _tokenize_template(template)
    ast, _, _ = _parse_nodes(tokens)
    root_vars: set[str] = set()
    paths: set[str] = set()
    filters_used: set[str] = set()
    unknown_filters: set[str] = set()
    loop_vars: set[str] = set()

    def scan_expr(expr: str, locals_set: set[str]) -> None:
        parts = _split_outside_quotes(expr, "|")
        base = parts[0].strip() if parts else ""
        is_lit, _ = _parse_literal(base)
        if base and not is_lit and re.match(r"^[A-Za-z_]", base):
            root = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)", base)
            if root and root.group(1) not in locals_set and root.group(1) != "loop":
                root_vars.add(root.group(1))
                paths.add(base)
        for fraw in parts[1:]:
            fname, _ = _parse_filter_call(fraw)
            filters_used.add(fname)
            if fname not in _FILTER_DOCS:
                unknown_filters.add(fname)

    def scan_nodes(nodes: list[dict[str, Any]], locals_set: set[str]) -> None:
        for n in nodes:
            if n["kind"] == "var":
                scan_expr(n["expr"], locals_set)
            elif n["kind"] == "if":
                for cond, body in n["branches"]:
                    if cond:
                        for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_.]*", cond):
                            if tok not in ("and", "or", "not", "in", "True", "False", "None", "true", "false", "null"):
                                root = tok.split(".", 1)[0]
                                if root not in locals_set and root != "loop":
                                    root_vars.add(root)
                                    paths.add(tok)
                    scan_nodes(body, locals_set)
            elif n["kind"] == "for":
                scan_expr(n["iter_expr"], locals_set)
                inner_locals = set(locals_set) | set(n["targets"])
                loop_vars.update(n["targets"])
                scan_nodes(n["body"], inner_locals)
                scan_nodes(n["else_body"], locals_set)

    scan_nodes(ast, set())
    return {
        "root_variables": sorted(root_vars),
        "paths": sorted(paths),
        "loop_variables": sorted(loop_vars),
        "filters_used": sorted(filters_used),
        "unknown_filters": sorted(unknown_filters),
    }


def lint_template(template: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate template syntax, sandbox rules, filters, and optional missing context keys."""
    issues: list[dict[str, str]] = []
    try:
        info = extract_variables(template)
    except TemplateError as exc:
        return {"valid": False, "issue_count": 1, "issues": [{"rule": "syntax", "message": str(exc)}]}
    for uf in info["unknown_filters"]:
        issues.append({"rule": "unknown-filter", "message": f"Unknown filter: {uf!r}"})
    if re.search(r"__[a-zA-Z0-9_]+__", template):
        issues.append({"rule": "blocked-dunder", "message": "Dunder attribute access is blocked by sandbox."})
    missing: list[str] = []
    if isinstance(context, dict):
        for var in info["root_variables"]:
            if var not in context:
                missing.append(var)
                issues.append({"rule": "missing-variable", "message": f"Context is missing variable {var!r}"})
    return {
        "valid": len([i for i in issues if i["rule"] in ("syntax", "unknown-filter", "blocked-dunder")]) == 0,
        "issue_count": len(issues),
        "missing_variables": missing,
        "issues": issues,
        "metadata": info,
    }


def batch_render(
    template: str,
    contexts: list[dict[str, Any]],
    strict_undefined: bool = False,
    autoescape: bool = False,
) -> dict[str, Any]:
    """Render one template over a list of context dicts."""
    if not isinstance(contexts, list):
        raise ValueError("contexts must be a list of objects")
    outputs: list[dict[str, Any]] = []
    errors = 0
    for idx, ctx in enumerate(contexts):
        try:
            res = render_template(template, ctx, strict_undefined=strict_undefined, autoescape=autoescape)
            outputs.append({"index": idx, "ok": True, "rendered": res["rendered"]})
        except (TemplateError, ValueError) as exc:
            errors += 1
            outputs.append({"index": idx, "ok": False, "error": str(exc)})
    return {"total": len(contexts), "success_count": len(contexts) - errors, "error_count": errors, "outputs": outputs}


def list_filters() -> dict[str, Any]:
    """Return built-in safe filter catalog."""
    return {"count": len(_FILTER_DOCS), "filters": _FILTER_DOCS}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "render_template":
            res = render_template(
                template=args["template"],
                context=args.get("context"),
                strict_undefined=bool(args.get("strict_undefined", False)),
                autoescape=bool(args.get("autoescape", False)),
            )
        elif tool_name == "extract_variables":
            res = extract_variables(template=args["template"])
        elif tool_name == "lint_template":
            res = lint_template(template=args["template"], context=args.get("context"))
        elif tool_name == "batch_render":
            res = batch_render(
                template=args["template"],
                contexts=args["contexts"],
                strict_undefined=bool(args.get("strict_undefined", False)),
                autoescape=bool(args.get("autoescape", False)),
            )
        elif tool_name == "list_filters":
            res = list_filters()
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Sandboxed Jinja-lite template engine")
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
