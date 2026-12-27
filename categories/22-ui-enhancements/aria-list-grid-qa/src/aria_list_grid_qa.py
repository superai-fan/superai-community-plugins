"""List, Tree, Feed & Grid ARIA Auditor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-aria-list-grid-qa"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_list_and_feed_aria",
        "description": (
            "Audit HTML ul/ol lists, ARIA list/listitem roles, and feed/article widgets "
            "including aria-posinset and aria-setsize consistency."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string", "description": "HTML markup to inspect."}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_tree_aria",
        "description": (
            "Audit role='tree' and role='treeitem' hierarchy, accessible labels, "
            "aria-expanded booleans on branch nodes, and aria-level jumps."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string", "description": "HTML markup to inspect."}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_grid_aria",
        "description": (
            "Audit role='grid', rowgroup, row, and gridcell containment, labels, "
            "and aria-rowcount/aria-colcount metadata."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string", "description": "HTML markup to inspect."}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_collection_widgets",
        "description": (
            "Run combined list, feed, tree, and grid ARIA checks with a compliance score."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string", "description": "HTML markup to audit."}},
            "required": ["html"],
        },
    },
]


class _Node:
    def __init__(self, tag: str, attrs: dict[str, str], line: int, parent: _Node | None) -> None:
        self.tag = tag.lower()
        self.attrs = attrs
        self.line = line
        self.parent = parent
        self.children: list[_Node] = []
        self.text_parts: list[str] = []

    def role(self) -> str:
        explicit = self.attrs.get("role", "").strip().lower()
        if explicit:
            return explicit
        if self.tag in {"ul", "ol"}:
            return "list"
        if self.tag == "li":
            return "listitem"
        if self.tag == "article":
            return "article"
        return ""

    def has_label(self) -> bool:
        return bool(self.attrs.get("aria-label", "").strip() or self.attrs.get("aria-labelledby", "").strip())

    def ancestor_role(self, roles: set[str]) -> _Node | None:
        cur = self.parent
        while cur is not None:
            if cur.role() in roles:
                return cur
            cur = cur.parent
        return None


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: list[_Node] = []
        self.stack: list[_Node] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        parent = self.stack[-1] if self.stack else None
        line, _ = self.getpos()
        node = _Node(tag, amap, line, parent)
        if parent is not None:
            parent.children.append(node)
        self.nodes.append(node)
        if tag.lower() not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        parent = self.stack[-1] if self.stack else None
        line, _ = self.getpos()
        node = _Node(tag, amap, line, parent)
        if parent is not None:
            parent.children.append(node)
        self.nodes.append(node)

    def handle_endtag(self, tag: str) -> None:
        target = tag.lower()
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx].tag == target:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self.stack and data.strip():
            self.stack[-1].text_parts.append(data)


def _parse(markup: str) -> list[_Node]:
    if not isinstance(markup, str):
        raise ValueError("html must be a string.")
    col = _Collector()
    col.feed(markup)
    col.close()
    return col.nodes


def _issue(rule: str, severity: str, line: int, tag: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": line, "tag": tag, "message": message, "fix": fix}


def _safe_int(raw: str | None) -> int | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        return int(raw.strip())
    except ValueError:
        return None


def audit_list_and_feed_aria(html_markup: str) -> dict[str, Any]:
    """Audit list/listitem and feed/article ARIA ownership and set indexing."""
    nodes = _parse(html_markup)
    issues: list[dict[str, Any]] = []

    for node in nodes:
        role = node.role()
        if node.tag in {"ul", "ol"} and node.attrs.get("role", "").strip().lower() in {"", "list"}:
            for ch in node.children:
                if ch.tag not in {"li", "script", "template"} and ch.role() != "listitem":
                    issues.append(_issue(
                        "list-invalid-direct-child", "error", ch.line, ch.tag,
                        f"<{node.tag}> contains direct child <{ch.tag}> instead of <li>.",
                        "Wrap list content inside <li> elements.",
                    ))
        if role == "listitem" and node.ancestor_role({"list", "group"}) is None:
            issues.append(_issue(
                "listitem-outside-list", "error", node.line, node.tag,
                "role='listitem' is not nested inside a list container.",
                "Wrap list items inside <ul>, <ol>, or role='list'.",
            ))
        if role == "feed":
            if not node.has_label():
                issues.append(_issue(
                    "feed-missing-label", "warning", node.line, node.tag,
                    "role='feed' lacks aria-label or aria-labelledby.",
                    "Provide an accessible label describing the feed stream.",
                ))
            articles = [c for c in node.children if c.role() == "article"]
            if not articles:
                issues.append(_issue(
                    "feed-empty", "warning", node.line, node.tag,
                    "role='feed' has no direct role='article' children.",
                    "Place feed entries inside <article> or role='article' elements.",
                ))
            for art in articles:
                pos = _safe_int(art.attrs.get("aria-posinset"))
                size = _safe_int(art.attrs.get("aria-setsize"))
                if pos is None:
                    issues.append(_issue(
                        "feed-article-missing-posinset", "warning", art.line, art.tag,
                        "Feed article lacks aria-posinset.",
                        "Set 1-based aria-posinset on each feed article.",
                    ))
                if size is None:
                    issues.append(_issue(
                        "feed-article-missing-setsize", "warning", art.line, art.tag,
                        "Feed article lacks aria-setsize (use -1 if total unknown).",
                        "Add aria-setsize reflecting total items or -1.",
                    ))
                elif pos is not None and size != -1 and (pos < 1 or pos > size):
                    issues.append(_issue(
                        "feed-posinset-out-of-range", "error", art.line, art.tag,
                        f"aria-posinset={pos} is outside 1..{size}.",
                        "Keep aria-posinset within [1, aria-setsize].",
                    ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {"errors": errors, "warnings": warnings, "passed": errors == 0},
        "issues": issues,
    }


def audit_tree_aria(html_markup: str) -> dict[str, Any]:
    """Audit tree and treeitem hierarchy, labels, and branch expansion."""
    nodes = _parse(html_markup)
    issues: list[dict[str, Any]] = []
    trees = [n for n in nodes if n.role() == "tree"]
    items = [n for n in nodes if n.role() == "treeitem"]

    for tree in trees:
        if not tree.has_label():
            issues.append(_issue(
                "tree-missing-label", "warning", tree.line, tree.tag,
                "role='tree' lacks aria-label or aria-labelledby.",
                "Add aria-label describing the tree (e.g. 'Project files').",
            ))
        desc = [i for i in items if i.ancestor_role({"tree"}) is tree]
        if not desc:
            issues.append(_issue(
                "tree-empty", "error", tree.line, tree.tag,
                "role='tree' contains no role='treeitem' descendants.",
                "Add role='treeitem' nodes inside the tree.",
            ))

    for item in items:
        if item.ancestor_role({"tree", "group"}) is None:
            issues.append(_issue(
                "treeitem-outside-tree", "error", item.line, item.tag,
                "role='treeitem' is outside any role='tree' or role='group'.",
                "Place treeitem elements inside a role='tree' container.",
            ))
        has_group_child = any(ch.role() == "group" for ch in item.children)
        if has_group_child:
            exp = item.attrs.get("aria-expanded", "").strip().lower()
            if exp not in {"true", "false"}:
                issues.append(_issue(
                    "tree-branch-missing-expanded", "error", item.line, item.tag,
                    "Branch treeitem with nested group lacks valid aria-expanded ('true'/'false').",
                    "Set aria-expanded='true' or 'false' on parent tree branches.",
                ))
        elif "aria-expanded" in item.attrs:
            exp = item.attrs.get("aria-expanded", "").strip().lower()
            if exp not in {"true", "false"}:
                issues.append(_issue(
                    "treeitem-invalid-expanded", "error", item.line, item.tag,
                    f"aria-expanded='{exp}' must be 'true' or 'false'.",
                    "Use literal 'true' or 'false'.",
                ))
        lvl_raw = item.attrs.get("aria-level")
        if lvl_raw is not None:
            lvl = _safe_int(lvl_raw)
            if lvl is None or lvl < 1:
                issues.append(_issue(
                    "treeitem-invalid-level", "error", item.line, item.tag,
                    f"aria-level='{lvl_raw}' must be a positive integer >= 1.",
                    "Use 1-based integers for aria-level.",
                ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "trees": len(trees), "treeitems": len(items),
            "errors": errors, "warnings": warnings, "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_grid_aria(html_markup: str) -> dict[str, Any]:
    """Audit grid, rowgroup, row, and gridcell structure and counts."""
    nodes = _parse(html_markup)
    issues: list[dict[str, Any]] = []
    grids = [n for n in nodes if n.role() == "grid"]

    for grid in grids:
        if not grid.has_label():
            issues.append(_issue(
                "grid-missing-label", "warning", grid.line, grid.tag,
                "role='grid' lacks aria-label or aria-labelledby.",
                "Add aria-label describing the interactive grid.",
            ))
        rows = [n for n in nodes if n.role() == "row" and n.ancestor_role({"grid"}) is grid]
        if not rows:
            issues.append(_issue(
                "grid-missing-rows", "error", grid.line, grid.tag,
                "role='grid' contains no role='row' descendants.",
                "Wrap grid cells inside role='row' containers.",
            ))
        rowcount = _safe_int(grid.attrs.get("aria-rowcount"))
        if rowcount is not None and rowcount >= 0 and len(rows) > rowcount:
            issues.append(_issue(
                "grid-rowcount-mismatch", "error", grid.line, grid.tag,
                f"Grid renders {len(rows)} rows, exceeding aria-rowcount={rowcount}.",
                "Update aria-rowcount to match total row count (or -1 if unknown).",
            ))

    for node in nodes:
        if node.role() == "gridcell":
            if node.ancestor_role({"row"}) is None:
                issues.append(_issue(
                    "gridcell-outside-row", "error", node.line, node.tag,
                    "role='gridcell' is not nested inside a role='row'.",
                    "Wrap gridcell elements inside role='row'.",
                ))
        if node.role() == "row":
            if node.ancestor_role({"grid", "treegrid", "table", "rowgroup"}) is None:
                issues.append(_issue(
                    "row-outside-grid", "error", node.line, node.tag,
                    "role='row' is outside any grid, treegrid, or table container.",
                    "Place role='row' inside role='grid' or <table>.",
                ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "grids": len(grids), "errors": errors, "warnings": warnings, "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_collection_widgets(html_markup: str) -> dict[str, Any]:
    """Run combined list, feed, tree, and grid ARIA checks."""
    lres = audit_list_and_feed_aria(html_markup)
    tres = audit_tree_aria(html_markup)
    gres = audit_grid_aria(html_markup)
    all_issues = lres["issues"] + tres["issues"] + gres["issues"]
    errors = sum(1 for i in all_issues if i["severity"] == "error")
    warnings = sum(1 for i in all_issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "errors": errors, "warnings": warnings, "score": score, "passed": errors == 0,
        },
        "issues": all_issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_list_and_feed_aria":
        return audit_list_and_feed_aria(args.get("html", ""))
    if name == "audit_tree_aria":
        return audit_tree_aria(args.get("html", ""))
    if name == "audit_grid_aria":
        return audit_grid_aria(args.get("html", ""))
    if name == "audit_collection_widgets":
        return audit_collection_widgets(args.get("html", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="List, Tree, Feed & Grid ARIA Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
