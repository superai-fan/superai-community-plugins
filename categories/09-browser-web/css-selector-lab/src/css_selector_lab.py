"""Pure-stdlib CSS selector parser, specificity calculator, HTML matcher, and cascade resolver."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-selector-lab"

_VOID_TAGS: frozenset[str] = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})
_ATTR_RE = re.compile(
    r"""^\s*([a-zA-Z0-9_:\-]+)(?:\s*(\^=|\$=|\*=|~=|\|=|=)\s*(?:"([^"]*)"|'([^']*)'|([^\s\]"']+)))?(?:\s+([iIsS]))?\s*$"""
)
_NTH_RE = re.compile(r"^\s*(?:(odd|even)|([+-]?\d*)n(?:\s*([+-]\s*\d+))?|([+-]?\d+))\s*$", re.IGNORECASE)
_CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_IDENT_CHAR_RE = re.compile(r"[a-zA-Z0-9_\-\\]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_selector",
        "description": "Parse a CSS selector or comma-separated selector list into compound tokens, combinators, and specificity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "selector": {"type": "string", "description": "CSS selector string (may include commas)."},
            },
            "required": ["selector"],
        },
    },
    {
        "name": "calculate_specificity",
        "description": "Calculate and rank (ID, class, element) specificity tuples for one or more CSS selectors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "selectors": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["selectors"],
        },
    },
    {
        "name": "match_selector",
        "description": "Match a CSS selector against raw HTML using a pure-stdlib DOM parser.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "selector": {"type": "string", "description": "CSS selector to evaluate."},
                "html": {"type": "string", "description": "Raw HTML snippet or document."},
            },
            "required": ["selector", "html"],
        },
    },
    {
        "name": "audit_stylesheet",
        "description": "Audit CSS rules for duplicate, over-qualified, high-specificity, !important, or unused selectors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "html": {"type": "string", "description": "Optional HTML document to detect unused selectors."},
                "max_depth": {"type": "integer", "description": "Max recommended compound depth (default: 4)."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "resolve_cascade_winner",
        "description": "Resolve winning CSS declarations for elements matching competing rules by !important, specificity, and order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML document or snippet."},
                "rules": {"type": "array", "items": {"type": "object"}, "description": "List of {selector, declarations, important?, order?}."},
                "css": {"type": "string", "description": "Optional raw CSS stylesheet text instead of rules."},
                "target_selector": {"type": "string", "description": "Optional filter selector for inspected elements."},
            },
            "required": ["html"],
        },
    },
]


@dataclass
class _Node:
    tag: str
    attrs: dict[str, str]
    parent: _Node | None = None
    children: list[_Node] = field(default_factory=list)
    text_parts: list[str] = field(default_factory=list)
    index: int = 0

    def classes(self) -> set[str]:
        raw = self.attrs.get("class", "")
        return {c for c in raw.split() if c}

    def siblings(self) -> list[_Node]:
        if self.parent is None:
            return [self]
        return self.parent.children

    def css_path(self) -> str:
        parts: list[str] = []
        cur: _Node | None = self
        while cur is not None and cur.tag != "#document":
            seg = cur.tag
            if cur.attrs.get("id"):
                seg += f"#{cur.attrs['id']}"
            elif cur.attrs.get("class"):
                first_cls = cur.attrs["class"].split()[0]
                seg += f".{first_cls}"
            parts.append(seg)
            cur = cur.parent
        return " > ".join(reversed(parts))

    def text_preview(self, limit: int = 80) -> str:
        raw = " ".join(" ".join(self.text_parts).split())
        if len(raw) > limit:
            return raw[: limit - 3] + "..."
        return raw


class _MiniDOMBuilder(HTMLParser):
    """Build a lightweight element tree from HTML using stdlib html.parser."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node(tag="#document", attrs={}, index=0)
        self._stack: list[_Node] = [self.root]
        self._all_nodes: list[_Node] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs if k}
        node = _Node(tag=lower, attrs=attr_map, parent=self._stack[-1], index=len(self._all_nodes) + 1)
        self._stack[-1].children.append(node)
        self._all_nodes.append(node)
        if lower not in _VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs if k}
        node = _Node(tag=lower, attrs=attr_map, parent=self._stack[-1], index=len(self._all_nodes) + 1)
        self._stack[-1].children.append(node)
        self._all_nodes.append(node)

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        for idx in range(len(self._stack) - 1, 0, -1):
            if self._stack[idx].tag == lower:
                del self._stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if len(self._stack) > 1:
            self._stack[-1].text_parts.append(data)

    def nodes(self) -> list[_Node]:
        return self._all_nodes


def _build_dom(html: str) -> list[_Node]:
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    builder = _MiniDOMBuilder()
    builder.feed(html)
    builder.close()
    return builder.nodes()


def _split_top_level(text: str, sep: str) -> list[str]:
    """Split a string on sep ignoring delimiters inside (), [], and quotes."""
    parts: list[str] = []
    buf: list[str] = []
    paren = 0
    bracket = 0
    quote_char: str | None = None
    for ch in text:
        if quote_char:
            buf.append(ch)
            if ch == quote_char:
                quote_char = None
            continue
        if ch in ('"', "'"):
            quote_char = ch
            buf.append(ch)
        elif ch == "(":
            paren += 1
            buf.append(ch)
        elif ch == ")":
            paren = max(0, paren - 1)
            buf.append(ch)
        elif ch == "[":
            bracket += 1
            buf.append(ch)
        elif ch == "]":
            bracket = max(0, bracket - 1)
            buf.append(ch)
        elif ch == sep and paren == 0 and bracket == 0:
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _read_balanced(text: str, start: int, open_ch: str, close_ch: str) -> tuple[str, int]:
    """Read text inside balanced open_ch/close_ch starting at index start (pointing at open_ch)."""
    depth = 0
    quote_char: str | None = None
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if quote_char:
            if ch == quote_char:
                quote_char = None
        elif ch in ('"', "'"):
            quote_char = ch
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
        i += 1
    raise ValueError(f"Unclosed '{open_ch}' in selector: {text}")


def _read_ident(text: str, start: int) -> tuple[str, int]:
    i = start
    n = len(text)
    while i < n and _IDENT_CHAR_RE.match(text[i]):
        i += 1
    return text[start:i], i


def _parse_compound(raw: str) -> dict[str, Any]:
    """Parse a single compound selector (no combinators)."""
    tag: str | None = None
    universal = False
    ids: list[str] = []
    classes: list[str] = []
    attrs: list[dict[str, Any]] = []
    pseudo_classes: list[dict[str, Any]] = []
    pseudo_elements: list[str] = []

    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "*":
            universal = True
            i += 1
        elif ch == "#":
            ident, i = _read_ident(raw, i + 1)
            if not ident:
                raise ValueError(f"Empty ID selector in '{raw}'")
            ids.append(ident)
        elif ch == ".":
            ident, i = _read_ident(raw, i + 1)
            if not ident:
                raise ValueError(f"Empty class selector in '{raw}'")
            classes.append(ident)
        elif ch == "[":
            body, i = _read_balanced(raw, i, "[", "]")
            match = _ATTR_RE.match(body)
            if not match:
                raise ValueError(f"Invalid attribute selector '[{body}]'")
            name, op, dq, sq, uq, flag = match.groups()
            val = dq if dq is not None else sq if sq is not None else uq
            attrs.append({
                "name": name.lower(),
                "op": op or None,
                "value": val,
                "case_insensitive": bool(flag and flag.lower() == "i"),
            })
        elif ch == ":":
            if i + 1 < n and raw[i + 1] == ":":
                ident, i = _read_ident(raw, i + 2)
                if not ident:
                    raise ValueError(f"Empty pseudo-element in '{raw}'")
                pseudo_elements.append(ident.lower())
            else:
                ident, i = _read_ident(raw, i + 1)
                if not ident:
                    raise ValueError(f"Empty pseudo-class in '{raw}'")
                arg: str | None = None
                if i < n and raw[i] == "(":
                    arg, i = _read_balanced(raw, i, "(", ")")
                    arg = arg.strip()
                pseudo_classes.append({"name": ident.lower(), "arg": arg})
        elif _IDENT_CHAR_RE.match(ch):
            ident, i = _read_ident(raw, i)
            tag = ident.lower()
        else:
            raise ValueError(f"Unexpected token '{ch}' in selector '{raw}'")

    return {
        "raw": raw,
        "tag": tag,
        "universal": universal,
        "ids": ids,
        "classes": classes,
        "attrs": attrs,
        "pseudo_classes": pseudo_classes,
        "pseudo_elements": pseudo_elements,
    }


def _tokenize_complex(selector: str) -> list[dict[str, Any]]:
    """Split a complex selector into alternating compound selectors and combinators."""
    tokens: list[dict[str, Any]] = []
    buf: list[str] = []
    paren = 0
    bracket = 0
    quote_char: str | None = None
    pending_comb: str | None = None
    saw_space = False

    def _flush_compound() -> None:
        nonlocal pending_comb, saw_space
        raw = "".join(buf).strip()
        buf.clear()
        if not raw:
            return
        comb = pending_comb if pending_comb is not None else (" " if saw_space and tokens else None)
        tokens.append({"combinator": comb, "compound": _parse_compound(raw)})
        pending_comb = None
        saw_space = False

    for ch in selector.strip():
        if quote_char:
            buf.append(ch)
            if ch == quote_char:
                quote_char = None
            continue
        if ch in ('"', "'"):
            quote_char = ch
            buf.append(ch)
        elif ch == "(":
            paren += 1
            buf.append(ch)
        elif ch == ")":
            paren = max(0, paren - 1)
            buf.append(ch)
        elif ch == "[":
            bracket += 1
            buf.append(ch)
        elif ch == "]":
            bracket = max(0, bracket - 1)
            buf.append(ch)
        elif paren == 0 and bracket == 0 and ch in (">", "+", "~"):
            _flush_compound()
            pending_comb = ch
            saw_space = False
        elif paren == 0 and bracket == 0 and ch.isspace():
            if buf:
                _flush_compound()
            saw_space = True
        else:
            buf.append(ch)

    _flush_compound()
    if not tokens:
        raise ValueError(f"Empty CSS selector: '{selector}'")
    return tokens


def _spec_tuple(tokens: list[dict[str, Any]]) -> tuple[int, int, int]:
    """Compute CSS specificity (a=IDs, b=classes/attrs/pseudo-classes, c=elements/pseudo-elements)."""
    a = 0
    b = 0
    c = 0
    for step in tokens:
        comp = step["compound"]
        a += len(comp["ids"])
        b += len(comp["classes"]) + len(comp["attrs"])
        if comp["tag"]:
            c += 1
        c += len(comp["pseudo_elements"])
        for pc in comp["pseudo_classes"]:
            pname = pc["name"]
            parg = pc["arg"]
            if pname == "where":
                continue
            if pname in ("is", "not", "has") and parg:
                sub_specs = [_spec_tuple(_tokenize_complex(sub)) for sub in _split_top_level(parg, ",")]
                if sub_specs:
                    ma, mb, mc = max(sub_specs)
                    a += ma
                    b += mb
                    c += mc
            else:
                b += 1
    return (a, b, c)


def parse_selector(selector: str) -> dict[str, Any]:
    """Parse a CSS selector or selector list into structured AST tokens and specificity."""
    if not isinstance(selector, str) or not selector.strip():
        raise ValueError("selector must be a non-empty string")
    parts = _split_top_level(selector, ",")
    if not parts:
        raise ValueError("selector must contain at least one valid selector")
    parsed_list: list[dict[str, Any]] = []
    for part in parts:
        tokens = _tokenize_complex(part)
        spec = _spec_tuple(tokens)
        parsed_list.append({
            "selector": part,
            "depth": len(tokens),
            "specificity": list(spec),
            "specificity_score": spec[0] * 10000 + spec[1] * 100 + spec[2],
            "parts": tokens,
        })
    return {
        "raw": selector,
        "count": len(parsed_list),
        "selectors": parsed_list,
    }


def calculate_specificity(selectors: list[str]) -> dict[str, Any]:
    """Compute and rank CSS specificity tuples for a list of selectors."""
    if not isinstance(selectors, list) or not selectors:
        raise ValueError("selectors must be a non-empty list of strings")
    items: list[dict[str, Any]] = []
    for sel in selectors:
        parsed = parse_selector(str(sel))
        for entry in parsed["selectors"]:
            items.append({
                "selector": entry["selector"],
                "specificity": entry["specificity"],
                "tuple_str": f"({entry['specificity'][0]}, {entry['specificity'][1]}, {entry['specificity'][2]})",
                "score": entry["specificity_score"],
                "depth": entry["depth"],
            })
    ranked = sorted(items, key=lambda x: (-x["score"], x["selector"]))
    return {
        "count": len(items),
        "highest": ranked[0] if ranked else None,
        "ranked": ranked,
    }


def _match_nth(expr: str, position: int) -> bool:
    """Evaluate a CSS :nth-child(an+b) expression (1-based position)."""
    m = _NTH_RE.match(expr)
    if not m:
        return False
    keyword, a_str, b_str, only_num = m.groups()
    if keyword:
        return position % 2 == 1 if keyword.lower() == "odd" else position % 2 == 0
    if only_num is not None:
        return position == int(only_num)
    if a_str in ("", "+"):
        step = 1
    elif a_str == "-":
        step = -1
    else:
        step = int(a_str)
    offset = int(b_str.replace(" ", "")) if b_str else 0
    if step == 0:
        return position == offset
    diff = position - offset
    return diff % step == 0 and (diff // step) >= 0


def _match_attr(node: _Node, attr_spec: dict[str, Any]) -> bool:
    name = attr_spec["name"]
    if name not in node.attrs:
        return False
    op = attr_spec["op"]
    if op is None:
        return True
    actual = node.attrs[name]
    expected = attr_spec["value"] or ""
    if attr_spec["case_insensitive"]:
        actual = actual.lower()
        expected = expected.lower()
    if op == "=":
        return actual == expected
    if op == "~=":
        return expected in actual.split()
    if op == "|=":
        return actual == expected or actual.startswith(f"{expected}-")
    if op == "^=":
        return bool(expected) and actual.startswith(expected)
    if op == "$=":
        return bool(expected) and actual.endswith(expected)
    if op == "*=":
        return bool(expected) and expected in actual
    return False


def _match_pseudo(node: _Node, pc: dict[str, Any]) -> bool:
    name = pc["name"]
    arg = pc["arg"] or ""
    sibs = node.siblings()
    pos = sibs.index(node) + 1 if node in sibs else 1
    if name == "first-child":
        return pos == 1
    if name == "last-child":
        return pos == len(sibs)
    if name == "only-child":
        return len(sibs) == 1
    if name == "nth-child":
        return _match_nth(arg, pos)
    if name == "nth-last-child":
        return _match_nth(arg, len(sibs) - pos + 1)
    if name == "first-of-type":
        same = [s for s in sibs if s.tag == node.tag]
        return bool(same) and same[0] is node
    if name == "last-of-type":
        same = [s for s in sibs if s.tag == node.tag]
        return bool(same) and same[-1] is node
    if name == "empty":
        return not node.children and not "".join(node.text_parts).strip()
    if name == "root":
        return node.parent is not None and node.parent.tag == "#document"
    if name == "checked":
        return "checked" in node.attrs
    if name == "disabled":
        return "disabled" in node.attrs
    if name == "not" and arg:
        return not any(_matches_tokens(node, _tokenize_complex(s)) for s in _split_top_level(arg, ","))
    if name in ("is", "where") and arg:
        return any(_matches_tokens(node, _tokenize_complex(s)) for s in _split_top_level(arg, ","))
    return True


def _matches_compound(node: _Node, comp: dict[str, Any]) -> bool:
    if comp["tag"] and node.tag != comp["tag"]:
        return False
    if comp["ids"]:
        node_id = node.attrs.get("id", "")
        if any(node_id != expected for expected in comp["ids"]):
            return False
    if comp["classes"]:
        node_classes = node.classes()
        if not set(comp["classes"]).issubset(node_classes):
            return False
    for attr_spec in comp["attrs"]:
        if not _match_attr(node, attr_spec):
            return False
    for pc in comp["pseudo_classes"]:
        if not _match_pseudo(node, pc):
            return False
    return True


def _matches_tokens(node: _Node, tokens: list[dict[str, Any]], idx: int | None = None) -> bool:
    """Right-to-left selector matcher over _Node tree."""
    pos = len(tokens) - 1 if idx is None else idx
    step = tokens[pos]
    if not _matches_compound(node, step["compound"]):
        return False
    if pos == 0:
        return True
    comb = step["combinator"]
    if comb == ">":
        parent = node.parent
        return parent is not None and parent.tag != "#document" and _matches_tokens(parent, tokens, pos - 1)
    if comb == " ":
        cur = node.parent
        while cur is not None and cur.tag != "#document":
            if _matches_tokens(cur, tokens, pos - 1):
                return True
            cur = cur.parent
        return False
    if comb == "+":
        sibs = node.siblings()
        ni = sibs.index(node)
        return ni > 0 and _matches_tokens(sibs[ni - 1], tokens, pos - 1)
    if comb == "~":
        sibs = node.siblings()
        ni = sibs.index(node)
        return any(_matches_tokens(sibs[j], tokens, pos - 1) for j in range(ni - 1, -1, -1))
    return False


def match_selector(selector: str, html: str) -> dict[str, Any]:
    """Match a CSS selector (or list) against raw HTML."""
    parsed = parse_selector(selector)
    nodes = _build_dom(html)
    matched: list[_Node] = []
    seen: set[int] = set()
    for node in nodes:
        if any(_matches_tokens(node, entry["parts"]) for entry in parsed["selectors"]):
            if node.index not in seen:
                seen.add(node.index)
                matched.append(node)
    return {
        "selector": selector,
        "total_elements": len(nodes),
        "match_count": len(matched),
        "matches": [
            {
                "tag": n.tag,
                "id": n.attrs.get("id"),
                "classes": sorted(n.classes()),
                "attrs": n.attrs,
                "path": n.css_path(),
                "text": n.text_preview(),
            }
            for n in matched
        ],
    }


def _parse_css_rules(css: str) -> list[dict[str, Any]]:
    """Parse flat CSS rule blocks into selector + declarations list."""
    cleaned = _CSS_COMMENT_RE.sub("", css)
    rules: list[dict[str, Any]] = []
    order = 0
    i = 0
    n = len(cleaned)
    while i < n:
        brace_open = cleaned.find("{", i)
        if brace_open == -1:
            break
        sel_block = cleaned[i:brace_open].strip()
        if sel_block.startswith("@"):
            _, i = _read_balanced(cleaned, brace_open, "{", "}")
            continue
        body, i = _read_balanced(cleaned, brace_open, "{", "}")
        decls: list[dict[str, Any]] = []
        for stmt in body.split(";"):
            if ":" not in stmt:
                continue
            prop, val = stmt.split(":", 1)
            prop = prop.strip().lower()
            val = val.strip()
            important = False
            if re.search(r"!important\s*$", val, re.IGNORECASE):
                important = True
                val = re.sub(r"\s*!important\s*$", "", val, flags=re.IGNORECASE).strip()
            if prop:
                decls.append({"property": prop, "value": val, "important": important})
        for sel in _split_top_level(sel_block, ","):
            order += 1
            rules.append({"selector": sel, "declarations": decls, "order": order})
    return rules


def audit_stylesheet(css: str, html: str | None = None, max_depth: int = 4) -> dict[str, Any]:
    """Audit a CSS stylesheet for duplicates, over-qualification, !important, and unused rules."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_css_rules(css)
    nodes = _build_dom(html) if html is not None else None

    counts: Counter[str] = Counter()
    over_qualified: list[dict[str, Any]] = []
    deep_selectors: list[dict[str, Any]] = []
    important_hits: list[dict[str, Any]] = []
    unused: list[str] = []
    invalid: list[dict[str, str]] = []

    for rule in rules:
        sel = rule["selector"]
        counts[sel] += 1
        try:
            tokens = _tokenize_complex(sel)
            spec = _spec_tuple(tokens)
        except ValueError as exc:
            invalid.append({"selector": sel, "error": str(exc)})
            continue

        if len(tokens) > max_depth:
            deep_selectors.append({"selector": sel, "depth": len(tokens)})

        for step in tokens:
            comp = step["compound"]
            if comp["ids"] and (comp["tag"] or comp["classes"]):
                over_qualified.append({"selector": sel, "reason": "id_qualified_with_tag_or_class", "specificity": list(spec)})
                break

        for decl in rule["declarations"]:
            if decl["important"]:
                important_hits.append({"selector": sel, "property": decl["property"], "value": decl["value"]})

        if nodes is not None and not any(_matches_tokens(n, tokens) for n in nodes):
            if sel not in unused:
                unused.append(sel)

    duplicates = [{"selector": s, "count": c} for s, c in sorted(counts.items()) if c > 1]
    score = max(
        0,
        100
        - len(duplicates) * 8
        - len(over_qualified) * 6
        - len(deep_selectors) * 5
        - len(important_hits) * 7
        - len(unused) * 4
        - len(invalid) * 15,
    )
    return {
        "rule_count": len(rules),
        "score": score,
        "duplicates": duplicates,
        "over_qualified": over_qualified,
        "deep_selectors": deep_selectors,
        "important_declarations": important_hits,
        "unused_selectors": unused,
        "invalid_selectors": invalid,
    }


def resolve_cascade_winner(
    html: str,
    rules: list[dict[str, Any]] | None = None,
    css: str | None = None,
    target_selector: str | None = None,
) -> dict[str, Any]:
    """Compute winning CSS declarations per element by !important, specificity, and source order."""
    nodes = _build_dom(html)
    normalized_rules: list[dict[str, Any]] = []
    if css is not None:
        normalized_rules.extend(_parse_css_rules(css))
    if rules is not None:
        if not isinstance(rules, list):
            raise ValueError("rules must be a list of objects")
        base_order = len(normalized_rules)
        for idx, r in enumerate(rules, start=1):
            if not isinstance(r, dict) or "selector" not in r:
                raise ValueError("Each rule must be an object with 'selector'")
            decls_raw = r.get("declarations", {})
            rule_imp = bool(r.get("important", False))
            decls: list[dict[str, Any]] = []
            if isinstance(decls_raw, dict):
                for prop, val in decls_raw.items():
                    vstr = str(val).strip()
                    imp = rule_imp
                    if re.search(r"!important\s*$", vstr, re.IGNORECASE):
                        imp = True
                        vstr = re.sub(r"\s*!important\s*$", "", vstr, flags=re.IGNORECASE).strip()
                    decls.append({"property": str(prop).strip().lower(), "value": vstr, "important": imp})
            elif isinstance(decls_raw, list):
                decls = decls_raw
            normalized_rules.append({
                "selector": str(r["selector"]),
                "declarations": decls,
                "order": int(r.get("order", base_order + idx)),
            })

    if not normalized_rules:
        raise ValueError("Provide either 'rules' or 'css'")

    target_entries = parse_selector(target_selector)["selectors"] if target_selector else None
    parsed_rules = []
    for nr in normalized_rules:
        for entry in parse_selector(nr["selector"])["selectors"]:
            parsed_rules.append({
                "selector": entry["selector"],
                "parts": entry["parts"],
                "specificity": tuple(entry["specificity"]),
                "order": nr["order"],
                "declarations": nr["declarations"],
            })

    results: list[dict[str, Any]] = []
    for node in nodes:
        if target_entries and not any(_matches_tokens(node, te["parts"]) for te in target_entries):
            continue
        winners: dict[str, dict[str, Any]] = {}
        for pr in parsed_rules:
            if not _matches_tokens(node, pr["parts"]):
                continue
            for decl in pr["declarations"]:
                prop = decl["property"]
                rank = (1 if decl.get("important") else 0, pr["specificity"], pr["order"])
                existing = winners.get(prop)
                if existing is None or rank >= existing["_rank"]:
                    winners[prop] = {
                        "property": prop,
                        "value": decl["value"],
                        "winner_selector": pr["selector"],
                        "specificity": list(pr["specificity"]),
                        "important": bool(decl.get("important")),
                        "order": pr["order"],
                        "_rank": rank,
                    }
        if winners:
            clean_winners = {k: {fk: fv for fk, fv in v.items() if fk != "_rank"} for k, v in sorted(winners.items())}
            results.append({"path": node.css_path(), "tag": node.tag, "computed": clean_winners})

    return {"element_count": len(results), "elements": results}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_selector":
            res = parse_selector(args["selector"])
        elif tool_name == "calculate_specificity":
            res = calculate_specificity(args["selectors"])
        elif tool_name == "match_selector":
            res = match_selector(args["selector"], args["html"])
        elif tool_name == "audit_stylesheet":
            res = audit_stylesheet(
                args["css"],
                html=args.get("html"),
                max_depth=int(args.get("max_depth", 4)),
            )
        elif tool_name == "resolve_cascade_winner":
            res = resolve_cascade_winner(
                args["html"],
                rules=args.get("rules"),
                css=args.get("css"),
                target_selector=args.get("target_selector"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pure-stdlib CSS selector lab")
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
