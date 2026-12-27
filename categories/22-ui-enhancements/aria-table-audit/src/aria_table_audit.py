"""Pure-stdlib HTML data grid and sortable table ARIA accessibility auditor."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-aria-table-audit"

_VALID_ARIA_SORT = {"ascending", "descending", "other", "none"}
_VALID_SCOPES = {"col", "row", "colgroup", "rowgroup"}
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_data_table",
        "description": "Audit HTML tables for captions, thead, header scopes, nesting smells, and scroll wrappers.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_sortable_headers",
        "description": "Audit aria-sort values, interactive buttons inside sortable th cells, and active sort counts.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "check_cell_associations",
        "description": "Verify td headers references match existing th IDs and check merged cell complexity.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "generate_aria_grid_report",
        "description": "Run all table and sortable-header ARIA audits and emit an aggregate score.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]


class _Node:
    def __init__(self, tag: str, attrs: dict[str, str]) -> None:
        self.tag = tag
        self.attrs = attrs
        self.children: list[_Node] = []

    def descendants(self) -> list[_Node]:
        out: list[_Node] = []
        for ch in self.children:
            out.append(ch)
            out.extend(ch.descendants())
        return out


class _TableTreeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = _Node("root", {})
        self.stack: list[_Node] = [self.root]
        self.tables: list[tuple[_Node, bool]] = []
        self.nested_table_count = 0

    def _has_scroll_wrapper(self) -> bool:
        for anc in reversed(self.stack):
            if anc.attrs.get("role", "").lower() == "region" and anc.attrs.get("tabindex") == "0":
                return True
        return False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else v) for k, v in attrs}
        node = _Node(t, amap)
        if t == "table":
            if any(anc.tag == "table" for anc in self.stack):
                self.nested_table_count += 1
            self.tables.append((node, self._has_scroll_wrapper()))
        self.stack[-1].children.append(node)
        if t not in _VOID_TAGS:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == t:
                del self.stack[idx:]
                break


def _parse(markup: str) -> _TableTreeParser:
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    parser = _TableTreeParser()
    parser.feed(markup)
    return parser


def _issue(issues: list[dict[str, str]], severity: str, rule: str, target: str, en: str, zh: str) -> None:
    issues.append({"severity": severity, "rule": rule, "target": target, "message_en": en, "message_zh": zh})


def audit_data_table(markup: str) -> dict[str, Any]:
    """Audit structural table accessibility rules."""
    parser = _parse(markup)
    issues: list[dict[str, str]] = []
    if not parser.tables:
        _issue(issues, "error", "no-table", "document", "No <table> element found.", "未检测到 <table> 元素。")
    if parser.nested_table_count > 0:
        _issue(
            issues,
            "warning",
            "nested-table",
            "table",
            f"Found {parser.nested_table_count} nested <table> element(s); avoid layout tables.",
            f"检测到 {parser.nested_table_count} 处嵌套表格，请避免使用表格进行页面布局。",
        )

    for idx, (tbl, has_wrap) in enumerate(parser.tables, start=1):
        label = tbl.attrs.get("id") or f"table[{idx}]"
        desc = tbl.descendants()
        has_caption = any(d.tag == "caption" for d in desc) or bool(tbl.attrs.get("aria-label") or tbl.attrs.get("aria-labelledby"))
        has_thead = any(d.tag == "thead" for d in desc)
        ths = [d for d in desc if d.tag == "th"]
        missing_scope = [d for d in ths if d.attrs.get("scope", "").lower() not in _VALID_SCOPES]

        if not has_caption:
            _issue(issues, "warning", "missing-caption", label, "Provide a <caption> or aria-label for the table.", "请为表格添加 <caption> 或 aria-label 标题。")
        if not has_thead:
            _issue(issues, "warning", "missing-thead", label, "Wrap header rows inside <thead>.", "请将表头行包裹在 <thead> 中。")
        if not ths:
            _issue(issues, "error", "missing-th", label, "Data table has no <th> header cells.", "数据表缺少 <th> 表头单元格。")
        elif missing_scope:
            _issue(
                issues,
                "warning",
                "missing-scope",
                label,
                f"{len(missing_scope)} <th> cell(s) lack explicit scope='col' or 'row'.",
                f"有 {len(missing_scope)} 个 <th> 缺少显式 scope='col' 或 'row'。",
            )
        if not has_wrap:
            _issue(
                issues,
                "info",
                "missing-scroll-wrapper",
                label,
                "Wrap wide tables in a <div role='region' aria-label='...' tabindex='0'> for keyboard scrolling.",
                "建议用可聚焦的 role='region' 容器包裹宽表格以支持键盘横向滚动。",
            )

    penalty = sum(20 if i["severity"] == "error" else (10 if i["severity"] == "warning" else 3) for i in issues)
    return {
        "table_count": len(parser.tables),
        "score": max(0, 100 - penalty),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_sortable_headers(markup: str) -> dict[str, Any]:
    """Audit aria-sort attributes and sortable header button wiring."""
    parser = _parse(markup)
    issues: list[dict[str, str]] = []
    sortable_count = 0

    for idx, (tbl, _) in enumerate(parser.tables, start=1):
        label = tbl.attrs.get("id") or f"table[{idx}]"
        active_sorts: list[str] = []
        for d in tbl.descendants():
            if d.tag == "th" and "aria-sort" in d.attrs:
                sortable_count += 1
                val = d.attrs["aria-sort"].lower().strip()
                target = d.attrs.get("id") or f"{label}.th"
                if val not in _VALID_ARIA_SORT:
                    _issue(
                        issues,
                        "error",
                        "invalid-aria-sort",
                        target,
                        f"Invalid aria-sort='{val}'; use ascending, descending, other, or none.",
                        f"无效的 aria-sort='{val}'。",
                    )
                if val in {"ascending", "descending"}:
                    active_sorts.append(target)
                has_button = any(ch.tag == "button" for ch in d.descendants())
                if not has_button:
                    _issue(
                        issues,
                        "warning",
                        "sort-header-missing-button",
                        target,
                        "Place a native <button> inside sortable <th> headers for keyboard activation.",
                        "可排序表头 <th> 内部建议放置原生 <button> 以支持键盘触发排序。",
                    )
        if len(active_sorts) > 1:
            _issue(
                issues,
                "warning",
                "multiple-active-sorts",
                label,
                f"{len(active_sorts)} columns are simultaneously marked ascending/descending.",
                f"检测到 {len(active_sorts)} 列同时处于激活排序状态。",
            )

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "sortable_header_count": sortable_count,
        "score": max(0, 100 - penalty),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def check_cell_associations(markup: str) -> dict[str, Any]:
    """Verify td headers attributes point to valid th IDs and inspect merged cells."""
    parser = _parse(markup)
    issues: list[dict[str, str]] = []
    checked_refs = 0

    for idx, (tbl, _) in enumerate(parser.tables, start=1):
        label = tbl.attrs.get("id") or f"table[{idx}]"
        desc = tbl.descendants()
        th_ids = {d.attrs["id"] for d in desc if d.tag == "th" and d.attrs.get("id")}
        has_merged_headers = any(
            d.tag == "th" and (int(d.attrs.get("colspan", "1") or "1") > 1 or int(d.attrs.get("rowspan", "1") or "1") > 1)
            for d in desc
            if d.attrs.get("colspan", "1").isdigit() and d.attrs.get("rowspan", "1").isdigit()
        )
        tds_with_headers = 0
        for d in desc:
            if d.tag == "td" and d.attrs.get("headers", "").strip():
                tds_with_headers += 1
                for ref in d.attrs["headers"].split():
                    checked_refs += 1
                    if ref not in th_ids:
                        _issue(
                            issues,
                            "error",
                            "broken-cell-header-ref",
                            label,
                            f"<td> headers references missing <th> id '{ref}'.",
                            f"<td> 的 headers 属性引用了不存在的 <th> ID '{ref}'。",
                        )
        if has_merged_headers and tds_with_headers == 0:
            _issue(
                issues,
                "warning",
                "complex-table-missing-headers",
                label,
                "Tables with merged header cells should link data cells via id/headers attributes.",
                "包含合并表头的复杂表格建议通过 id/headers 显式关联数据单元格。",
            )

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "checked_references": checked_refs,
        "score": max(0, 100 - penalty),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def generate_aria_grid_report(markup: str) -> dict[str, Any]:
    """Run all table ARIA checks and compute a combined score."""
    r1 = audit_data_table(markup)
    r2 = audit_sortable_headers(markup)
    r3 = check_cell_associations(markup)
    all_issues = r1["issues"] + r2["issues"] + r3["issues"]
    penalty = sum(20 if i["severity"] == "error" else (10 if i["severity"] == "warning" else 3) for i in all_issues)
    score = max(0, 100 - penalty)
    return {
        "table_count": r1["table_count"],
        "sortable_header_count": r2["sortable_header_count"],
        "score": score,
        "passed": score >= 80 and not any(i["severity"] == "error" for i in all_issues),
        "issue_count": len(all_issues),
        "issues": all_issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-aria-table-audit."""
    args = arguments or {}
    if name in {"audit_data_table", "audit_sortable_headers", "check_cell_associations", "generate_aria_grid_report"}:
        if "html" not in args:
            raise ValueError("Missing required argument: html")
    if name == "audit_data_table":
        return audit_data_table(str(args["html"]))
    if name == "audit_sortable_headers":
        return audit_sortable_headers(str(args["html"]))
    if name == "check_cell_associations":
        return check_cell_associations(str(args["html"]))
    if name == "generate_aria_grid_report":
        return generate_aria_grid_report(str(args["html"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HTML Data Grid & Sortable Table ARIA QA")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
