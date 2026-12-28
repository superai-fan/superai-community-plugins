"""Pure-stdlib RFC 4514 LDAP DN and RFC 4515 search filter parser and matcher."""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ldap-dn-parser"

_SPECIAL_DN_CHARS = set(',+"\\<>;')
_ATTR_RE = re.compile(r"^[A-Za-z][A-Za-z0-9-]*$|^\d+(?:\.\d+)+$")
_HEX_ESC_RE = re.compile(r"\\([0-9A-Fa-f]{2})")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_dn",
        "description": "Parse and canonicalize an RFC 4514 LDAP Distinguished Name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dn": {"type": "string"},
            },
            "required": ["dn"],
        },
    },
    {
        "name": "escape_dn_value",
        "description": "Escape a raw RDN attribute value safely according to RFC 4514.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "parse_and_validate_filter",
        "description": "Parse and validate an RFC 4515 LDAP search filter into a structured AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter_str": {"type": "string"},
            },
            "required": ["filter_str"],
        },
    },
    {
        "name": "match_entry_filter",
        "description": "Evaluate an RFC 4515 LDAP search filter against a directory entry dict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entry": {"type": "object"},
                "filter_str": {"type": "string"},
            },
            "required": ["entry", "filter_str"],
        },
    },
    {
        "name": "evaluate_group_membership",
        "description": "Evaluate direct and transitive nested LDAP group membership with cycle protection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_entry": {"type": "object"},
                "group_dn": {"type": "string"},
                "nested_groups": {"type": "object"},
                "base_dn": {"type": "string"},
            },
            "required": ["user_entry", "group_dn"],
        },
    },
]


def escape_dn_value(value: str) -> dict[str, Any]:
    """Escape an RDN attribute value per RFC 4514."""
    if not isinstance(value, str):
        raise ValueError("value must be a string")
    out: list[str] = []
    n = len(value)
    for idx, ch in enumerate(value):
        if ch in _SPECIAL_DN_CHARS:
            out.append("\\" + ch)
        elif ch == "#" and idx == 0:
            out.append("\\#")
        elif ch == " " and (idx == 0 or idx == n - 1):
            out.append("\\ ")
        elif ord(ch) == 0:
            out.append("\\00")
        else:
            out.append(ch)
    escaped = "".join(out)
    return {"raw": value, "escaped": escaped, "changed": escaped != value}


def _unescape_dn_value(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1]
    res: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if i + 2 < len(text) and all(c in "0123456789abcdefABCDEF" for c in text[i + 1:i + 3]):
                res.append(chr(int(text[i + 1:i + 3], 16)))
                i += 3
                continue
            res.append(nxt)
            i += 2
            continue
        res.append(ch)
        i += 1
    return "".join(res)


def _split_dn(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    in_quotes = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            buf.append(ch)
            buf.append(text[i + 1])
            i += 2
            continue
        if ch == '"':
            in_quotes = not in_quotes
            buf.append(ch)
        elif ch == sep and not in_quotes:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    if in_quotes:
        raise ValueError("Unterminated double quote in DN")
    parts.append("".join(buf))
    return parts


def parse_dn(dn: str) -> dict[str, Any]:
    """Parse and canonicalize an RFC 4514 LDAP Distinguished Name."""
    if not isinstance(dn, str) or not dn.strip():
        raise ValueError("dn must be a non-empty string")
    raw_rdns = _split_dn(dn.strip(), ",")
    rdns: list[list[dict[str, str]]] = []
    canonical_rdns: list[str] = []

    for raw_rdn in raw_rdns:
        seg = raw_rdn.strip()
        if not seg:
            raise ValueError(f"Empty RDN component in DN: {dn!r}")
        avas_raw = _split_dn(seg, "+")
        avas: list[dict[str, str]] = []
        canon_avas: list[str] = []
        for ava in avas_raw:
            if "=" not in ava:
                raise ValueError(f"Missing '=' in RDN component: {ava!r}")
            attr_raw, val_raw = ava.split("=", 1)
            attr = attr_raw.strip().lower()
            if not _ATTR_RE.match(attr):
                raise ValueError(f"Invalid LDAP attribute name: {attr_raw!r}")
            val = _unescape_dn_value(val_raw)
            esc = escape_dn_value(val)["escaped"]
            avas.append({"attribute": attr, "value": val, "escaped": esc})
            canon_avas.append(f"{attr}={esc}")
        # Sort multi-valued RDN components deterministically
        paired = sorted(zip(avas, canon_avas), key=lambda x: (x[0]["attribute"], x[0]["value"].lower()))
        rdns.append([p[0] for p in paired])
        canonical_rdns.append("+".join(p[1] for p in paired))

    canonical = ",".join(canonical_rdns)
    parent = ",".join(canonical_rdns[1:]) if len(canonical_rdns) > 1 else ""
    leaf = rdns[0][0]
    return {
        "raw": dn,
        "canonical": canonical,
        "canonical_lower": canonical.lower(),
        "depth": len(rdns),
        "leaf_attribute": leaf["attribute"],
        "leaf_value": leaf["value"],
        "parent_dn": parent,
        "rdns": rdns,
    }


def _unescape_filter_value(val: str) -> str:
    return _HEX_ESC_RE.sub(lambda m: chr(int(m.group(1), 16)), val)


class _FilterParser:
    def __init__(self, text: str) -> None:
        self.text = text.strip()
        self.pos = 0

    def _peek(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def parse(self) -> dict[str, Any]:
        if not self.text:
            raise ValueError("Filter string cannot be empty")
        node = self._parse_filter()
        if self.pos != len(self.text):
            raise ValueError(f"Unexpected trailing characters at position {self.pos}: {self.text[self.pos:]!r}")
        return node

    def _parse_filter(self) -> dict[str, Any]:
        if self._peek() != "(":
            raise ValueError(f"Expected '(' at position {self.pos}")
        self.pos += 1
        ch = self._peek()
        if ch in ("&", "|"):
            op = "and" if ch == "&" else "or"
            self.pos += 1
            children: list[dict[str, Any]] = []
            while self._peek() == "(":
                children.append(self._parse_filter())
            if not children:
                raise ValueError(f"Boolean operator '{ch}' requires at least one operand")
            if self._peek() != ")":
                raise ValueError(f"Expected ')' to close '{ch}' at position {self.pos}")
            self.pos += 1
            return {"op": op, "children": children}
        if ch == "!":
            self.pos += 1
            child = self._parse_filter()
            if self._peek() != ")":
                raise ValueError(f"Expected ')' to close '!' at position {self.pos}")
            self.pos += 1
            return {"op": "not", "child": child}

        close_idx = self.text.find(")", self.pos)
        if close_idx == -1:
            raise ValueError(f"Unclosed '(' starting at position {self.pos - 1}")
        body = self.text[self.pos:close_idx]
        self.pos = close_idx + 1
        if "(" in body:
            raise ValueError(f"Unescaped '(' inside filter assertion: {body!r}")

        for op_tok, op_name in ((">=", "gte"), ("<=", "lte"), ("~=", "approx"), ("=", "eq")):
            if op_tok in body:
                attr_raw, val_raw = body.split(op_tok, 1)
                attr = attr_raw.strip().lower()
                if not _ATTR_RE.match(attr):
                    raise ValueError(f"Invalid filter attribute '{attr_raw}'")
                if op_name == "eq" and val_raw == "*":
                    return {"op": "present", "attr": attr}
                if op_name == "eq" and "*" in val_raw:
                    return {"op": "substring", "attr": attr, "pattern": _unescape_filter_value(val_raw), "raw_pattern": val_raw}
                return {"op": op_name, "attr": attr, "value": _unescape_filter_value(val_raw)}
        raise ValueError(f"Missing comparison operator in filter assertion: {body!r}")


def parse_and_validate_filter(filter_str: str) -> dict[str, Any]:
    """Parse and validate an RFC 4515 LDAP search filter."""
    if not isinstance(filter_str, str):
        raise ValueError("filter_str must be a string")
    try:
        ast = _FilterParser(filter_str).parse()
        return {"valid": True, "filter": filter_str.strip(), "ast": ast, "error": None}
    except ValueError as exc:
        return {"valid": False, "filter": filter_str.strip(), "ast": None, "error": str(exc)}


def _eval_ast(node: dict[str, Any], lowered_entry: dict[str, list[str]]) -> bool:
    op = node["op"]
    if op == "and":
        return all(_eval_ast(c, lowered_entry) for c in node["children"])
    if op == "or":
        return any(_eval_ast(c, lowered_entry) for c in node["children"])
    if op == "not":
        return not _eval_ast(node["child"], lowered_entry)

    vals = lowered_entry.get(node["attr"], [])
    if op == "present":
        return bool(vals)
    if not vals:
        return False
    if op == "eq" or op == "approx":
        target = node["value"].lower()
        return any(v.lower() == target for v in vals)
    if op == "substring":
        pat = node["pattern"].lower()
        return any(fnmatch.fnmatchcase(v.lower(), pat) for v in vals)
    if op in ("gte", "lte"):
        target = node["value"]
        for v in vals:
            try:
                lv, rv = float(v), float(target)
                ok = lv >= rv if op == "gte" else lv <= rv
            except ValueError:
                ok = v.lower() >= target.lower() if op == "gte" else v.lower() <= target.lower()
            if ok:
                return True
        return False
    return False


def match_entry_filter(entry: dict[str, Any], filter_str: str) -> dict[str, Any]:
    """Match a directory entry dict against an RFC 4515 LDAP search filter."""
    if not isinstance(entry, dict):
        raise ValueError("entry must be an object")
    parsed = parse_and_validate_filter(filter_str)
    if not parsed["valid"]:
        raise ValueError(f"Invalid LDAP filter: {parsed['error']}")

    lowered: dict[str, list[str]] = {}
    for k, v in entry.items():
        lk = str(k).strip().lower()
        if v is None:
            continue
        if isinstance(v, list):
            lowered[lk] = [str(item) for item in v if item is not None]
        else:
            lowered[lk] = [str(v)]

    matched = _eval_ast(parsed["ast"], lowered)
    return {"matched": matched, "filter": parsed["filter"], "ast": parsed["ast"]}


def evaluate_group_membership(
    user_entry: dict[str, Any],
    group_dn: str,
    nested_groups: dict[str, list[str]] | None = None,
    base_dn: str | None = None,
) -> dict[str, Any]:
    """Evaluate direct and transitive nested group membership with cycle protection."""
    if not isinstance(user_entry, dict):
        raise ValueError("user_entry must be an object")
    target_canon = parse_dn(group_dn)["canonical_lower"]

    user_dn_raw = user_entry.get("dn")
    in_base: bool | None = None
    if base_dn:
        base_canon = parse_dn(base_dn)["canonical_lower"]
        if isinstance(user_dn_raw, str) and user_dn_raw.strip():
            u_canon = parse_dn(user_dn_raw)["canonical_lower"]
            in_base = u_canon == base_canon or u_canon.endswith("," + base_canon)
        else:
            in_base = False

    raw_memberships = user_entry.get("memberOf", user_entry.get("memberof", []))
    if isinstance(raw_memberships, str):
        raw_memberships = [raw_memberships]
    direct_groups = {parse_dn(str(g))["canonical_lower"] for g in (raw_memberships or []) if str(g).strip()}

    graph: dict[str, list[str]] = {}
    for g_key, parents in (nested_groups or {}).items():
        gk = parse_dn(str(g_key))["canonical_lower"]
        graph[gk] = [parse_dn(str(p))["canonical_lower"] for p in (parents or []) if str(p).strip()]

    visited: set[str] = set()
    queue = list(direct_groups)
    while queue:
        cur = queue.pop(0)
        if cur in visited:
            continue
        visited.add(cur)
        for parent in graph.get(cur, []):
            if parent not in visited:
                queue.append(parent)

    is_direct = target_canon in direct_groups
    is_member = target_canon in visited
    return {
        "group_dn": target_canon,
        "is_member": is_member,
        "is_direct_member": is_direct,
        "is_nested_member": is_member and not is_direct,
        "in_base_dn": in_base,
        "effective_groups": sorted(visited),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_dn":
            res = parse_dn(args["dn"])
        elif tool_name == "escape_dn_value":
            res = escape_dn_value(args["value"])
        elif tool_name == "parse_and_validate_filter":
            res = parse_and_validate_filter(args["filter_str"])
        elif tool_name == "match_entry_filter":
            res = match_entry_filter(args["entry"], args["filter_str"])
        elif tool_name == "evaluate_group_membership":
            res = evaluate_group_membership(
                args["user_entry"],
                args["group_dn"],
                args.get("nested_groups"),
                args.get("base_dn"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 4514/4515 LDAP DN and filter parser")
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
