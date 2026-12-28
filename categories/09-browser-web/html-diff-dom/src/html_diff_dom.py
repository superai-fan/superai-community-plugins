"""Pure-stdlib structural HTML DOM tree normalizer and differ."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from html import escape as html_escape
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-diff-dom"

_VOID_TAGS: frozenset[str] = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_dom",
        "description": "Normalize HTML into a canonical DOM tree with sorted attributes and collapsed whitespace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "ignore_attrs": {"type": "array", "items": {"type": "string"}},
                "ignore_tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["html"],
        },
    },
    {
        "name": "diff_html_dom",
        "description": "Compute structural DOM differences (added, removed, moved, attribute, and text changes) between two HTML documents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_a": {"type": "string"},
                "html_b": {"type": "string"},
                "ignore_attrs": {"type": "array", "items": {"type": "string"}},
                "ignore_tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["html_a", "html_b"],
        },
    },
    {
        "name": "check_dom_equivalent",
        "description": "Check whether two HTML snippets are structurally identical after whitespace and attr-order normalization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_a": {"type": "string"},
                "html_b": {"type": "string"},
                "ignore_attrs": {"type": "array", "items": {"type": "string"}},
                "ignore_tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["html_a", "html_b"],
        },
    },
    {
        "name": "render_diff_markdown",
        "description": "Render structural DOM differences between two HTML documents as a readable Markdown report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_a": {"type": "string"},
                "html_b": {"type": "string"},
                "ignore_attrs": {"type": "array", "items": {"type": "string"}},
                "ignore_tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["html_a", "html_b"],
        },
    },
    {
        "name": "dom_stats",
        "description": "Compute element count, max depth, tag histogram, and text length statistics for HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
]


@dataclass
class _DOMNode:
    tag: str
    attrs: dict[str, str]
    text_parts: list[str] = field(default_factory=list)
    children: list[_DOMNode] = field(default_factory=list)

    def text(self) -> str:
        return " ".join(" ".join(self.text_parts).split())

    def signature(self) -> str:
        attr_str = " ".join(f"{k}={v}" for k, v in sorted(self.attrs.items()))
        return f"{self.tag}[{attr_str}]::{self.text()}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag,
            "attrs": self.attrs,
            "text": self.text(),
            "children": [c.to_dict() for c in self.children],
        }

    def to_html(self, indent: int = 0) -> str:
        if self.tag == "#root":
            return "\n".join(c.to_html(0) for c in self.children)
        pad = "  " * indent
        attr_str = "".join(f' {k}="{html_escape(v, quote=True)}"' for k, v in sorted(self.attrs.items()))
        if self.tag in _VOID_TAGS:
            return f"{pad}<{self.tag}{attr_str} />"
        txt = html_escape(self.text())
        if not self.children:
            return f"{pad}<{self.tag}{attr_str}>{txt}</{self.tag}>"
        inner = []
        if txt:
            inner.append(f"{pad}  {txt}")
        for child in self.children:
            inner.append(child.to_html(indent + 1))
        return f"{pad}<{self.tag}{attr_str}>\n" + "\n".join(inner) + f"\n{pad}</{self.tag}>"


class _DOMBuilder(HTMLParser):
    def __init__(self, ignore_attrs: set[str], ignore_tags: set[str]) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _DOMNode(tag="#root", attrs={})
        self._stack: list[_DOMNode] = [self.root]
        self._ignore_attrs = ignore_attrs
        self._ignore_tags = ignore_tags
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        if lt in self._ignore_tags:
            if lt not in _VOID_TAGS:
                self._skip_depth += 1
            return
        if self._skip_depth > 0:
            if lt not in _VOID_TAGS:
                self._skip_depth += 1
            return

        clean_attrs: dict[str, str] = {}
        for k, v in attrs:
            if not k:
                continue
            lk = k.lower()
            if lk in self._ignore_attrs:
                continue
            val = " ".join((v or "").split())
            if lk == "class" and val:
                val = " ".join(sorted(set(val.split())))
            clean_attrs[lk] = val
        clean_attrs = dict(sorted(clean_attrs.items()))
        node = _DOMNode(tag=lt, attrs=clean_attrs)
        self._stack[-1].children.append(node)
        if lt not in _VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        if lt in self._ignore_tags or self._skip_depth > 0:
            return
        clean_attrs: dict[str, str] = {}
        for k, v in attrs:
            if not k:
                continue
            lk = k.lower()
            if lk in self._ignore_attrs:
                continue
            val = " ".join((v or "").split())
            if lk == "class" and val:
                val = " ".join(sorted(set(val.split())))
            clean_attrs[lk] = val
        self._stack[-1].children.append(_DOMNode(tag=lt, attrs=dict(sorted(clean_attrs.items()))))

    def handle_endtag(self, tag: str) -> None:
        lt = tag.lower()
        if self._skip_depth > 0:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        for idx in range(len(self._stack) - 1, 0, -1):
            if self._stack[idx].tag == lt:
                del self._stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._stack and data.strip():
            self._stack[-1].text_parts.append(data)


def _parse_dom(
    html: str,
    ignore_attrs: list[str] | None = None,
    ignore_tags: list[str] | None = None,
) -> _DOMNode:
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    ia = {str(a).strip().lower() for a in (ignore_attrs or [])}
    it = {str(t).strip().lower() for t in (ignore_tags or [])}
    builder = _DOMBuilder(ignore_attrs=ia, ignore_tags=it)
    builder.feed(html)
    builder.close()
    return builder.root


def normalize_dom(
    html: str,
    ignore_attrs: list[str] | None = None,
    ignore_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Canonicalize HTML into a deterministic DOM tree and formatted HTML string."""
    root = _parse_dom(html, ignore_attrs=ignore_attrs, ignore_tags=ignore_tags)
    return {
        "canonical_html": root.to_html(),
        "tree": root.to_dict()["children"],
    }


def _flatten_dom(node: _DOMNode, path: str, out: dict[str, _DOMNode]) -> None:
    if node.tag != "#root":
        out[path] = node
    counts: Counter[str] = Counter()
    for child in node.children:
        counts[child.tag] += 1
        cpath = f"{path}/{child.tag}[{counts[child.tag]}]" if path else f"/{child.tag}[{counts[child.tag]}]"
        _flatten_dom(child, cpath, out)


def diff_html_dom(
    html_a: str,
    html_b: str,
    ignore_attrs: list[str] | None = None,
    ignore_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Structurally diff two HTML documents into added/removed/moved/attr/text changes."""
    root_a = _parse_dom(html_a, ignore_attrs=ignore_attrs, ignore_tags=ignore_tags)
    root_b = _parse_dom(html_b, ignore_attrs=ignore_attrs, ignore_tags=ignore_tags)

    map_a: dict[str, _DOMNode] = {}
    map_b: dict[str, _DOMNode] = {}
    _flatten_dom(root_a, "", map_a)
    _flatten_dom(root_b, "", map_b)

    only_a = sorted(set(map_a) - set(map_b))
    only_b = sorted(set(map_b) - set(map_a))
    shared = sorted(set(map_a) & set(map_b))

    sig_a = {p: map_a[p].signature() for p in only_a}
    sig_b = {p: map_b[p].signature() for p in only_b}
    moved: list[dict[str, str]] = []
    matched_b: set[str] = set()
    removed: list[dict[str, Any]] = []

    for pa in only_a:
        sa = sig_a[pa]
        found_pb = next((pb for pb in only_b if pb not in matched_b and sig_b[pb] == sa and map_a[pa].text()), None)
        if found_pb is not None:
            matched_b.add(found_pb)
            moved.append({"from": pa, "to": found_pb, "tag": map_a[pa].tag, "text": map_a[pa].text()})
        else:
            removed.append({"path": pa, "tag": map_a[pa].tag, "attrs": map_a[pa].attrs, "text": map_a[pa].text()})

    added = [
        {"path": pb, "tag": map_b[pb].tag, "attrs": map_b[pb].attrs, "text": map_b[pb].text()}
        for pb in only_b
        if pb not in matched_b
    ]

    attr_changes: list[dict[str, Any]] = []
    text_changes: list[dict[str, str]] = []
    unchanged = 0
    for p in shared:
        na, nb = map_a[p], map_b[p]
        changed = False
        if na.attrs != nb.attrs:
            changed = True
            all_keys = sorted(set(na.attrs) | set(nb.attrs))
            diffs = {
                k: {"before": na.attrs.get(k), "after": nb.attrs.get(k)}
                for k in all_keys
                if na.attrs.get(k) != nb.attrs.get(k)
            }
            attr_changes.append({"path": p, "tag": na.tag, "changes": diffs})
        if na.text() != nb.text():
            changed = True
            text_changes.append({"path": p, "tag": na.tag, "before": na.text(), "after": nb.text()})
        if not changed:
            unchanged += 1

    total = max(len(map_a), len(map_b), 1)
    similarity = round((unchanged / total) * 100.0, 2)
    equal = not (added or removed or moved or attr_changes or text_changes)
    return {
        "equal": equal,
        "similarity_pct": 100.0 if equal else similarity,
        "summary": {
            "added": len(added),
            "removed": len(removed),
            "moved": len(moved),
            "attr_changes": len(attr_changes),
            "text_changes": len(text_changes),
            "unchanged": unchanged,
        },
        "added": added,
        "removed": removed,
        "moved": moved,
        "attr_changes": attr_changes,
        "text_changes": text_changes,
    }


def check_dom_equivalent(
    html_a: str,
    html_b: str,
    ignore_attrs: list[str] | None = None,
    ignore_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Return whether two HTML documents are structurally equivalent."""
    na = normalize_dom(html_a, ignore_attrs=ignore_attrs, ignore_tags=ignore_tags)["canonical_html"]
    nb = normalize_dom(html_b, ignore_attrs=ignore_attrs, ignore_tags=ignore_tags)["canonical_html"]
    return {"equivalent": na == nb}


def render_diff_markdown(
    html_a: str,
    html_b: str,
    ignore_attrs: list[str] | None = None,
    ignore_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Format structural HTML DOM diff as a Markdown report."""
    diff = diff_html_dom(html_a, html_b, ignore_attrs=ignore_attrs, ignore_tags=ignore_tags)
    if diff["equal"]:
        return {"equal": True, "markdown": "DOM trees are structurally identical (100% match)."}

    lines = [
        f"## DOM Diff Summary (similarity: {diff['similarity_pct']}%)",
        "",
        f"- Added: {diff['summary']['added']}",
        f"- Removed: {diff['summary']['removed']}",
        f"- Moved: {diff['summary']['moved']}",
        f"- Attr changes: {diff['summary']['attr_changes']}",
        f"- Text changes: {diff['summary']['text_changes']}",
    ]
    if diff["added"]:
        lines.extend(["", "### Added Nodes"])
        for item in diff["added"]:
            lines.append(f"- `{item['path']}` ({item['text'] or 'empty'})")
    if diff["removed"]:
        lines.extend(["", "### Removed Nodes"])
        for item in diff["removed"]:
            lines.append(f"- `{item['path']}` ({item['text'] or 'empty'})")
    if diff["moved"]:
        lines.extend(["", "### Moved Nodes"])
        for item in diff["moved"]:
            lines.append(f"- `{item['from']}` -> `{item['to']}` ({item['text']})")
    if diff["attr_changes"]:
        lines.extend(["", "### Attribute Changes"])
        for item in diff["attr_changes"]:
            lines.append(f"- `{item['path']}`: {json.dumps(item['changes'], ensure_ascii=False)}")
    if diff["text_changes"]:
        lines.extend(["", "### Text Changes"])
        for item in diff["text_changes"]:
            lines.append(f"- `{item['path']}`: `{item['before']}` -> `{item['after']}`")
    return {"equal": False, "markdown": "\n".join(lines)}


def dom_stats(html: str) -> dict[str, Any]:
    """Compute element count, depth, tag histogram, and text length for HTML."""
    root = _parse_dom(html)
    tag_counts: Counter[str] = Counter()
    max_depth = 0
    total_text_chars = 0

    def _walk(node: _DOMNode, depth: int) -> None:
        nonlocal max_depth, total_text_chars
        if node.tag != "#root":
            tag_counts[node.tag] += 1
            if depth > max_depth:
                max_depth = depth
            total_text_chars += len(node.text())
        for child in node.children:
            _walk(child, depth + 1)

    _walk(root, 0)
    return {
        "element_count": sum(tag_counts.values()),
        "max_depth": max_depth,
        "text_chars": total_text_chars,
        "tag_counts": dict(tag_counts.most_common(50)),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "normalize_dom":
            res = normalize_dom(args["html"], ignore_attrs=args.get("ignore_attrs"), ignore_tags=args.get("ignore_tags"))
        elif tool_name == "diff_html_dom":
            res = diff_html_dom(args["html_a"], args["html_b"], ignore_attrs=args.get("ignore_attrs"), ignore_tags=args.get("ignore_tags"))
        elif tool_name == "check_dom_equivalent":
            res = check_dom_equivalent(args["html_a"], args["html_b"], ignore_attrs=args.get("ignore_attrs"), ignore_tags=args.get("ignore_tags"))
        elif tool_name == "render_diff_markdown":
            res = render_diff_markdown(args["html_a"], args["html_b"], ignore_attrs=args.get("ignore_attrs"), ignore_tags=args.get("ignore_tags"))
        elif tool_name == "dom_stats":
            res = dom_stats(args["html"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML DOM structural differ")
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
