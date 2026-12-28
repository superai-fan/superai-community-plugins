"""HTML Table Normalizer & Accessibility Fixer (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-html-clean-table"

LEGACY_ATTRS = {
    "border", "cellpadding", "cellspacing", "bgcolor", "align", "valign",
    "width", "height", "frame", "rules", "nowrap", "style",
}
KEEP_CELL_ATTRS = {"colspan", "rowspan", "scope", "headers", "id"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_table_markup",
        "description": (
            "Audit raw HTML table markup for deprecated layout attributes, missing caption, "
            "missing thead/tbody grouping, missing th scope, and empty header cells."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string", "description": "Raw HTML table markup."}},
            "required": ["html"],
        },
    },
    {
        "name": "clean_and_fix_table",
        "description": (
            "Clean legacy table attributes, add caption/thead/tbody structure, set "
            "scope='col'/'row' headers, and wrap inside a responsive zero-CDN scroll container."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML table markup."},
                "caption": {"type": "string", "description": "Optional table caption if missing."},
                "row_headers": {"type": "boolean", "description": "Promote first body cell to <th scope='row'>."},
                "wrap_responsive": {"type": "boolean", "description": "Wrap table in overflow-x:auto region (default true)."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "strip_table_legacy_attrs",
        "description": (
            "Remove deprecated presentational attributes (border, cellpadding, bgcolor, "
            "style, width, etc.) while keeping structural spans intact."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string", "description": "Raw HTML table markup."}},
            "required": ["html"],
        },
    },
    {
        "name": "render_table_report",
        "description": (
            "Run before/after accessibility audit around clean_and_fix_table and report "
            "exact score delta and repairs made."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML table markup."},
                "caption": {"type": "string", "description": "Caption to apply when missing."},
                "row_headers": {"type": "boolean", "description": "Promote first column to row headers."},
            },
            "required": ["html"],
        },
    },
]


class _TableReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found_table = False
        self.has_caption = False
        self.has_thead = False
        self.has_tbody = False
        self.caption = ""
        self.rows: list[list[dict[str, Any]]] = []
        self.legacy_hits: list[dict[str, Any]] = []
        self._in_caption = False
        self._cap_parts: list[str] = []
        self._in_row = False
        self._cur_row: list[dict[str, Any]] = []
        self._in_cell = False
        self._cell_tag = "td"
        self._cell_attrs: dict[str, str] = {}
        self._cell_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        line, _ = self.getpos()
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        if t in {"table", "thead", "tbody", "tfoot", "tr", "td", "th"}:
            for k in amap:
                if k in LEGACY_ATTRS:
                    self.legacy_hits.append({"tag": t, "attr": k, "line": line})
        if t == "table":
            self.found_table = True
        elif t == "caption":
            self.has_caption = True
            self._in_caption = True
            self._cap_parts = []
        elif t == "thead":
            self.has_thead = True
        elif t == "tbody":
            self.has_tbody = True
        elif t == "tr":
            self._in_row = True
            self._cur_row = []
        elif t in {"td", "th"} and self._in_row:
            self._in_cell = True
            self._cell_tag = t
            self._cell_attrs = amap
            self._cell_parts = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "caption" and self._in_caption:
            self._in_caption = False
            self.caption = " ".join("".join(self._cap_parts).split())
        elif t in {"td", "th"} and self._in_cell:
            txt = " ".join("".join(self._cell_parts).split())
            self._cur_row.append({"tag": self._cell_tag, "attrs": self._cell_attrs, "text": txt})
            self._in_cell = False
        elif t == "tr" and self._in_row:
            if self._cur_row:
                self.rows.append(self._cur_row)
            self._in_row = False

    def handle_data(self, data: str) -> None:
        if self._in_caption:
            self._cap_parts.append(data)
        elif self._in_cell:
            self._cell_parts.append(data)


def _read_table(html_markup: str) -> _TableReader:
    if not isinstance(html_markup, str):
        raise ValueError("html must be a string.")
    reader = _TableReader()
    reader.feed(html_markup)
    reader.close()
    return reader


def _issue(rule: str, severity: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "message": message, "fix": fix}


def audit_table_markup(html_markup: str) -> dict[str, Any]:
    """Audit HTML table for deprecated layout attrs and WCAG 1.3.1 gaps."""
    r = _read_table(html_markup)
    if not r.found_table:
        raise ValueError("No <table> element found in HTML input.")
    issues: list[dict[str, Any]] = []

    if r.legacy_hits:
        unique_attrs = sorted({h["attr"] for h in r.legacy_hits})
        issues.append(_issue(
            "table-legacy-attrs", "warning",
            f"Found {len(r.legacy_hits)} deprecated presentational attribute(s): {', '.join(unique_attrs)}.",
            "Remove legacy layout attributes and move styling to CSS.",
        ))
    if not r.has_caption:
        issues.append(_issue(
            "table-missing-caption", "warning",
            "Table lacks a <caption> element describing its purpose.",
            "Add a concise <caption> inside <table>.",
        ))
    if not r.has_thead:
        issues.append(_issue(
            "table-missing-thead", "warning",
            "Table lacks a <thead> section wrapping header rows.",
            "Wrap header rows inside <thead>.",
        ))
    if not r.has_tbody:
        issues.append(_issue(
            "table-missing-tbody", "warning",
            "Table lacks an explicit <tbody> section.",
            "Wrap body data rows inside <tbody>.",
        ))

    th_count = 0
    for r_idx, row in enumerate(r.rows):
        for cell in row:
            if cell["tag"] == "th":
                th_count += 1
                if not cell["attrs"].get("scope", "").strip():
                    issues.append(_issue(
                        "th-missing-scope", "error",
                        f"Header cell '{cell['text'] or '(empty)'}' in row {r_idx + 1} lacks scope attribute.",
                        "Set scope='col' for column headers or scope='row' for row headers.",
                    ))
                if not cell["text"]:
                    issues.append(_issue(
                        "th-empty", "warning",
                        f"Empty <th> header cell found in row {r_idx + 1}.",
                        "Provide header text describing the column or row.",
                    ))
    if th_count == 0:
        issues.append(_issue(
            "table-no-headers", "error",
            "Table contains no <th> header cells.",
            "Promote header row cells to <th scope='col'>.",
        ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "row_count": len(r.rows),
            "th_count": th_count,
            "legacy_attr_count": len(r.legacy_hits),
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def _format_cell_attrs(attrs: dict[str, str], forced_scope: str | None = None) -> str:
    kept: dict[str, str] = {}
    for k, v in attrs.items():
        if k in KEEP_CELL_ATTRS and v:
            kept[k] = v
    if forced_scope and "scope" not in kept:
        kept["scope"] = forced_scope
    return "".join(f' {k}="{html.escape(v, quote=True)}"' for k, v in sorted(kept.items()))


def clean_and_fix_table(
    html_markup: str,
    caption: str = "",
    row_headers: bool = False,
    wrap_responsive: bool = True,
) -> dict[str, Any]:
    """Repair HTML table structure and emit clean responsive WCAG HTML."""
    r = _read_table(html_markup)
    if not r.found_table:
        raise ValueError("No <table> element found in HTML input.")
    final_caption = r.caption or caption.strip()
    repairs: list[str] = []
    if r.legacy_hits:
        repairs.append(f"Removed {len(r.legacy_hits)} deprecated layout attribute(s)")
    if not r.has_caption and final_caption:
        repairs.append("Added <caption>")
    if not r.has_thead and r.rows:
        repairs.append("Added <thead> and promoted first row to <th scope='col'>")
    if not r.has_tbody:
        repairs.append("Added <tbody>")

    parts = ['<table class="clean-table">']
    if final_caption:
        parts.append(f"  <caption>{html.escape(final_caption)}</caption>")
    if r.rows:
        head_row = r.rows[0]
        head_cells = []
        for cell in head_row:
            attr_s = _format_cell_attrs(cell["attrs"], forced_scope="col")
            head_cells.append(f"<th{attr_s}>{html.escape(cell['text'])}</th>")
        parts.append("  <thead>")
        parts.append("    <tr>" + "".join(head_cells) + "</tr>")
        parts.append("  </thead>")
        parts.append("  <tbody>")
        for body_row in r.rows[1:]:
            bcells = []
            for c_idx, cell in enumerate(body_row):
                if row_headers and c_idx == 0:
                    attr_s = _format_cell_attrs(cell["attrs"], forced_scope="row")
                    bcells.append(f"<th{attr_s}>{html.escape(cell['text'])}</th>")
                else:
                    is_th = cell["tag"] == "th"
                    attr_s = _format_cell_attrs(cell["attrs"], forced_scope="row" if is_th else None)
                    ctag = "th" if is_th else "td"
                    bcells.append(f"<{ctag}{attr_s}>{html.escape(cell['text'])}</{ctag}>")
            parts.append("    <tr>" + "".join(bcells) + "</tr>")
        parts.append("  </tbody>")
    parts.append("</table>")

    table_html = "\n".join(parts)
    if wrap_responsive:
        label = html.escape(final_caption or "Data table")
        table_html = (
            f'<div class="table-scroll" role="region" aria-label="{label}" '
            f'tabindex="0" style="overflow-x:auto;">\n{table_html}\n</div>'
        )
        repairs.append("Wrapped table in accessible scroll container")

    return {
        "plugin_id": PLUGIN_ID,
        "repairs_applied": repairs,
        "html": table_html,
    }


def strip_table_legacy_attrs(html_markup: str) -> dict[str, Any]:
    """Strip legacy attributes while preserving colspan/rowspan."""
    r = _read_table(html_markup)
    if not r.found_table:
        raise ValueError("No <table> element found in HTML input.")
    removed = [f"{h['tag']}@{h['attr']}" for h in r.legacy_hits]
    parts = ["<table>"]
    if r.caption:
        parts.append(f"  <caption>{html.escape(r.caption)}</caption>")
    for row in r.rows:
        cells = []
        for cell in row:
            attr_s = _format_cell_attrs(cell["attrs"])
            cells.append(f"<{cell['tag']}{attr_s}>{html.escape(cell['text'])}</{cell['tag']}>")
        parts.append("  <tr>" + "".join(cells) + "</tr>")
    parts.append("</table>")
    return {
        "plugin_id": PLUGIN_ID,
        "removed_count": len(removed),
        "removed": removed,
        "html": "\n".join(parts),
    }


def render_table_report(
    html_markup: str,
    caption: str = "",
    row_headers: bool = False,
) -> dict[str, Any]:
    """Audit table before and after repair and report score improvement."""
    before = audit_table_markup(html_markup)
    fixed = clean_and_fix_table(html_markup, caption=caption, row_headers=row_headers)
    after = audit_table_markup(fixed["html"])
    return {
        "plugin_id": PLUGIN_ID,
        "score_before": before["summary"]["score"],
        "score_after": after["summary"]["score"],
        "score_delta": round(after["summary"]["score"] - before["summary"]["score"], 1),
        "repairs_applied": fixed["repairs_applied"],
        "passed_after": after["summary"]["passed"],
        "html": fixed["html"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_table_markup":
        return audit_table_markup(args.get("html", ""))
    if name == "clean_and_fix_table":
        return clean_and_fix_table(
            html_markup=args.get("html", ""),
            caption=str(args.get("caption", "")),
            row_headers=bool(args.get("row_headers", False)),
            wrap_responsive=bool(args.get("wrap_responsive", True)),
        )
    if name == "strip_table_legacy_attrs":
        return strip_table_legacy_attrs(args.get("html", ""))
    if name == "render_table_report":
        return render_table_report(
            html_markup=args.get("html", ""),
            caption=str(args.get("caption", "")),
            row_headers=bool(args.get("row_headers", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="HTML Table Normalizer & Accessibility Fixer CLI")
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
