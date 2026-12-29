"""Pure-stdlib RFC 7644 SCIM 2.0 filter expression parser, validator, and evaluator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-scim-filter-lab"

_COMPARE_OPS = frozenset({"eq", "ne", "co", "sw", "ew", "gt", "ge", "lt", "le"})
_TOKEN_RE = re.compile(
    r'\s*(?:'
    r'(\()|(\))|(\[)|(\])|'
    r'"((?:\\.|[^"\\])*)"|'
    r'(-?\d+(?:\.\d+)?)|'
    r'([A-Za-z_][A-Za-z0-9_.:-]*)'
    r')'
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_scim_filter",
        "description": "Parse an RFC 7644 SCIM 2.0 filter expression into an AST.",
        "inputSchema": {
            "type": "object",
            "properties": {"filter_str": {"type": "string"}},
            "required": ["filter_str"],
        },
    },
    {
        "name": "validate_scim_filter",
        "description": "Validate SCIM filter syntax and optional attribute allowlist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter_str": {"type": "string"},
                "allowed_attributes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["filter_str"],
        },
    },
    {
        "name": "evaluate_scim_filter",
        "description": "Evaluate a SCIM 2.0 filter expression against a single user/group resource.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter_str": {"type": "string"},
                "resource": {"type": "object"},
            },
            "required": ["filter_str", "resource"],
        },
    },
    {
        "name": "filter_scim_resources",
        "description": "Filter a list of SCIM resources and return a ListResponse payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter_str": {"type": "string"},
                "resources": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["filter_str", "resources"],
        },
    },
    {
        "name": "explain_scim_filter",
        "description": "Summarize referenced attributes, operators used, and AST nesting depth.",
        "inputSchema": {
            "type": "object",
            "properties": {"filter_str": {"type": "string"}},
            "required": ["filter_str"],
        },
    },
]


def _tokenize(expr: str) -> list[tuple[str, Any]]:
    tokens: list[tuple[str, Any]] = []
    pos = 0
    n = len(expr)
    while pos < n:
        if expr[pos].isspace():
            pos += 1
            continue
        m = _TOKEN_RE.match(expr, pos)
        if not m:
            raise ValueError(f"Unexpected token at position {pos}: {expr[pos:pos + 16]!r}")
        if m.group(1):
            tokens.append(("LPAREN", "("))
        elif m.group(2):
            tokens.append(("RPAREN", ")"))
        elif m.group(3):
            tokens.append(("LBRACK", "["))
        elif m.group(4):
            tokens.append(("RBRACK", "]"))
        elif m.group(5) is not None:
            raw_s = m.group(5).replace('\\"', '"').replace("\\\\", "\\")
            tokens.append(("STR", raw_s))
        elif m.group(6) is not None:
            num_s = m.group(6)
            tokens.append(("NUM", float(num_s) if "." in num_s else int(num_s)))
        elif m.group(7) is not None:
            tokens.append(("WORD", m.group(7)))
        pos = m.end()
    return tokens


class _ScimParser:
    def __init__(self, expr: str) -> None:
        self.tokens = _tokenize(expr)
        self.pos = 0

    def _peek(self) -> tuple[str, Any] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _eat(self, expected_kind: str | None = None) -> tuple[str, Any]:
        tok = self._peek()
        if tok is None:
            raise ValueError(f"Unexpected end of filter (expected {expected_kind or 'token'})")
        if expected_kind and tok[0] != expected_kind:
            raise ValueError(f"Expected {expected_kind}, got {tok[0]} ({tok[1]!r})")
        self.pos += 1
        return tok

    def parse(self) -> dict[str, Any]:
        if not self.tokens:
            raise ValueError("Filter expression cannot be empty")
        node = self._parse_or()
        if self._peek() is not None:
            raise ValueError(f"Unexpected trailing token: {self._peek()[1]!r}")
        return node

    def _parse_or(self) -> dict[str, Any]:
        node = self._parse_and()
        while self._peek() and self._peek()[0] == "WORD" and self._peek()[1].lower() == "or":
            self._eat("WORD")
            right = self._parse_and()
            node = {"op": "or", "left": node, "right": right}
        return node

    def _parse_and(self) -> dict[str, Any]:
        node = self._parse_unary()
        while self._peek() and self._peek()[0] == "WORD" and self._peek()[1].lower() == "and":
            self._eat("WORD")
            right = self._parse_unary()
            node = {"op": "and", "left": node, "right": right}
        return node

    def _parse_unary(self) -> dict[str, Any]:
        tok = self._peek()
        if tok and tok[0] == "WORD" and tok[1].lower() == "not":
            self._eat("WORD")
            self._eat("LPAREN")
            child = self._parse_or()
            self._eat("RPAREN")
            return {"op": "not", "child": child}
        if tok and tok[0] == "LPAREN":
            self._eat("LPAREN")
            child = self._parse_or()
            self._eat("RPAREN")
            return child
        return self._parse_atom()

    def _parse_atom(self) -> dict[str, Any]:
        attr_tok = self._eat("WORD")
        attr = attr_tok[1]
        if self._peek() and self._peek()[0] == "LBRACK":
            self._eat("LBRACK")
            sub = self._parse_or()
            self._eat("RBRACK")
            return {"op": "valuePath", "attr": attr, "subfilter": sub}
        op_tok = self._eat("WORD")
        op = op_tok[1].lower()
        if op == "pr":
            return {"op": "pr", "attr": attr}
        if op not in _COMPARE_OPS:
            raise ValueError(f"Unsupported SCIM operator '{op_tok[1]}'")
        val_tok = self._peek()
        if val_tok is None:
            raise ValueError(f"Missing comparison value after operator '{op}'")
        self._eat()
        if val_tok[0] in ("STR", "NUM"):
            val: Any = val_tok[1]
        elif val_tok[0] == "WORD":
            lw = val_tok[1].lower()
            if lw == "true":
                val = True
            elif lw == "false":
                val = False
            elif lw == "null":
                val = None
            else:
                raise ValueError(f"Invalid literal value '{val_tok[1]}' (quote strings in double quotes)")
        else:
            raise ValueError(f"Invalid comparison value token: {val_tok[1]!r}")
        return {"op": op, "attr": attr, "value": val}


def parse_scim_filter(filter_str: str) -> dict[str, Any]:
    """Parse an RFC 7644 SCIM 2.0 filter string into a structured AST."""
    if not isinstance(filter_str, str):
        raise ValueError("filter_str must be a string")
    try:
        ast = _ScimParser(filter_str).parse()
        return {"valid": True, "filter": filter_str.strip(), "ast": ast, "error": None}
    except ValueError as exc:
        return {"valid": False, "filter": filter_str.strip(), "ast": None, "error": str(exc)}


def _collect_meta(node: dict[str, Any], attrs: set[str], ops: set[str], depth: int) -> int:
    op = node["op"]
    ops.add(op)
    if op in ("and", "or"):
        return max(_collect_meta(node["left"], attrs, ops, depth + 1), _collect_meta(node["right"], attrs, ops, depth + 1))
    if op == "not":
        return _collect_meta(node["child"], attrs, ops, depth + 1)
    attrs.add(node["attr"])
    if op == "valuePath":
        return _collect_meta(node["subfilter"], attrs, ops, depth + 1)
    return depth


def validate_scim_filter(filter_str: str, allowed_attributes: list[str] | None = None) -> dict[str, Any]:
    """Validate SCIM filter syntax and optional schema attribute allowlist."""
    parsed = parse_scim_filter(filter_str)
    if not parsed["valid"]:
        return {"valid": False, "error": parsed["error"], "disallowed_attributes": []}
    attrs: set[str] = set()
    ops: set[str] = set()
    _collect_meta(parsed["ast"], attrs, ops, 1)
    disallowed: list[str] = []
    if allowed_attributes is not None:
        allowed_l = {str(a).strip().lower() for a in allowed_attributes if str(a).strip()}
        disallowed = sorted(a for a in attrs if a.lower() not in allowed_l)
    return {
        "valid": not disallowed,
        "error": f"Disallowed attribute(s): {', '.join(disallowed)}" if disallowed else None,
        "attributes": sorted(attrs),
        "disallowed_attributes": disallowed,
    }


def _lookup_path(obj: dict[str, Any], path: str) -> tuple[bool, Any]:
    cur: Any = obj
    for seg in path.split("."):
        if not isinstance(cur, dict):
            return False, None
        matched_key = next((k for k in cur if k.lower() == seg.lower()), None)
        if matched_key is None:
            return False, None
        cur = cur[matched_key]
    return True, cur


def _cmp_values(op: str, actual: Any, target: Any) -> bool:
    if isinstance(actual, list):
        return any(_cmp_values(op, item, target) for item in actual)
    if isinstance(actual, str) and isinstance(target, str):
        al, tl = actual.lower(), target.lower()
        if op == "eq":
            return al == tl
        if op == "ne":
            return al != tl
        if op == "co":
            return tl in al
        if op == "sw":
            return al.startswith(tl)
        if op == "ew":
            return al.endswith(tl)
        if op == "gt":
            return al > tl
        if op == "ge":
            return al >= tl
        if op == "lt":
            return al < tl
        if op == "le":
            return al <= tl
        return False
    if op == "eq":
        return actual == target
    if op == "ne":
        return actual != target
    if isinstance(actual, (int, float)) and not isinstance(actual, bool) and isinstance(target, (int, float)) and not isinstance(target, bool):
        if op == "gt":
            return actual > target
        if op == "ge":
            return actual >= target
        if op == "lt":
            return actual < target
        if op == "le":
            return actual <= target
    return False


def _eval_node(node: dict[str, Any], resource: dict[str, Any]) -> bool:
    op = node["op"]
    if op == "and":
        return _eval_node(node["left"], resource) and _eval_node(node["right"], resource)
    if op == "or":
        return _eval_node(node["left"], resource) or _eval_node(node["right"], resource)
    if op == "not":
        return not _eval_node(node["child"], resource)
    found, val = _lookup_path(resource, node["attr"])
    if op == "pr":
        return found and val is not None and val != "" and val != []
    if op == "valuePath":
        if not found or not isinstance(val, list):
            return False
        return any(isinstance(item, dict) and _eval_node(node["subfilter"], item) for item in val)
    if not found:
        return op == "ne"
    return _cmp_values(op, val, node["value"])


def evaluate_scim_filter(filter_str: str, resource: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a SCIM 2.0 filter expression over a single resource object."""
    if not isinstance(resource, dict):
        raise ValueError("resource must be an object")
    parsed = parse_scim_filter(filter_str)
    if not parsed["valid"]:
        raise ValueError(f"Invalid SCIM filter: {parsed['error']}")
    matched = _eval_node(parsed["ast"], resource)
    return {"matched": matched, "filter": parsed["filter"]}


def filter_scim_resources(filter_str: str, resources: list[dict[str, Any]]) -> dict[str, Any]:
    """Filter a list of SCIM user/group objects and return a ListResponse envelope."""
    if not isinstance(resources, list):
        raise ValueError("resources must be a list of objects")
    parsed = parse_scim_filter(filter_str)
    if not parsed["valid"]:
        raise ValueError(f"Invalid SCIM filter: {parsed['error']}")
    matched = [r for r in resources if isinstance(r, dict) and _eval_node(parsed["ast"], r)]
    return {
        "schemas": ["urn:ietf:params:scim:api:messages:2.0:ListResponse"],
        "totalResults": len(matched),
        "Resources": matched,
    }


def explain_scim_filter(filter_str: str) -> dict[str, Any]:
    """Extract referenced attributes, operators, and depth from a SCIM filter."""
    parsed = parse_scim_filter(filter_str)
    if not parsed["valid"]:
        raise ValueError(f"Invalid SCIM filter: {parsed['error']}")
    attrs: set[str] = set()
    ops: set[str] = set()
    max_depth = _collect_meta(parsed["ast"], attrs, ops, 1)
    return {
        "filter": parsed["filter"],
        "attributes": sorted(attrs),
        "operators": sorted(ops),
        "max_depth": max_depth,
        "uses_value_path": "valuePath" in ops,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_scim_filter":
            res = parse_scim_filter(args["filter_str"])
        elif tool_name == "validate_scim_filter":
            res = validate_scim_filter(args["filter_str"], args.get("allowed_attributes"))
        elif tool_name == "evaluate_scim_filter":
            res = evaluate_scim_filter(args["filter_str"], args["resource"])
        elif tool_name == "filter_scim_resources":
            res = filter_scim_resources(args["filter_str"], args["resources"])
        elif tool_name == "explain_scim_filter":
            res = explain_scim_filter(args["filter_str"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 7644 SCIM 2.0 filter lab")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
