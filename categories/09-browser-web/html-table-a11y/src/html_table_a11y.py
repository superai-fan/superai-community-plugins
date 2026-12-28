"""Pure-stdlib HTML table accessibility auditor using html.parser."""

from __future__ import annotations

import argparse
from html import escape as html_escape
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-table-a11y"

_VALID_SCOPES: frozenset[str] = frozenset({"col", "row", "colgroup", "rowgroup"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_tables",
        "description": "Extract structural metadata for all HTML <table> elements via html.parser.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_table_a11y",
        "description": "Audit HTML tables for captions, thead/tbody, th scope, headers/id links, empty cells, and column counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "detect_layout_tables",
        "description": "Detect tables likely used for visual layout rather than structured data.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "verify_headers_id_map",
        "description": "Verify that all td/th headers attribute tokens resolve to valid th id values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_accessible_table",
        "description": "Generate a WCAG-compliant HTML data table snippet with caption, thead/tbody, and th scope.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "caption": {"type": "string"},
                "headers": {"type": "array", "items": {"type": "string"}},
                "rows": {"type": "array", "items": {"type": "array"}},
                "row_header_first_col": {"type": "boolean"},
            },
            "required": ["caption", "headers", "rows"],
        },
    },
]


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[dict[str, Any]] = []
        self._stack: list[dict[str, Any]] = []
        self._active_caption: dict[str, Any] | None = None
        self._active_cell: dict[str, Any] | None = None
        self._active_row: dict[str, Any] | None = None

    def _current(self) -> dict[str, Any] | None:
        return self._stack[-1] if self._stack else None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if lt == "table":
            nested = bool(self._stack)
            if nested:
                self._stack[-1]["nested_table_count"] += 1
            tbl = {
                "index": len(self.tables),
                "role": amap.get("role", "").lower(),
                "summary": amap.get("summary", ""),
                "aria_label": amap.get("aria-label", ""),
                "aria_labelledby": amap.get("aria-labelledby", ""),
                "nested": nested,
                "nested_table_count": 0,
                "has_caption": False,
                "caption_text_parts": [],
                "has_thead": False,
                "has_tbody": False,
                "has_tfoot": False,
                "rows": [],
                "th_cells": [],
                "td_cells": [],
                "cell_ids": [],
            }
            self.tables.append(tbl)
            self._stack.append(tbl)
            return

        tbl = self._current()
        if tbl is None:
            return
        if lt == "caption":
            tbl["has_caption"] = True
            self._active_caption = tbl
        elif lt == "thead":
            tbl["has_thead"] = True
        elif lt == "tbody":
            tbl["has_tbody"] = True
        elif lt == "tfoot":
            tbl["has_tfoot"] = True
        elif lt == "tr":
            row = {"cells": [], "col_span_total": 0}
            tbl["rows"].append(row)
            self._active_row = row
        elif lt in ("th", "td"):
            try:
                colspan = max(1, int(amap.get("colspan") or 1))
            except ValueError:
                colspan = 1
            cell_id = amap.get("id", "")
            if cell_id:
                tbl["cell_ids"].append(cell_id)
            cell = {
                "tag": lt,
                "id": cell_id or None,
                "scope": amap.get("scope", "").lower() or None,
                "headers": amap.get("headers", "").split() if amap.get("headers") else [],
                "colspan": colspan,
                "text_parts": [],
            }
            self._active_cell = cell
            if self._active_row is not None:
                self._active_row["cells"].append(cell)
                self._active_row["col_span_total"] += colspan
            if lt == "th":
                tbl["th_cells"].append(cell)
            else:
                tbl["td_cells"].append(cell)

    def handle_endtag(self, tag: str) -> None:
        lt = tag.lower()
        if lt == "table" and self._stack:
            self._stack.pop()
        elif lt == "caption":
            self._active_caption = None
        elif lt in ("th", "td"):
            self._active_cell = None
        elif lt == "tr":
            self._active_row = None

    def handle_data(self, data: str) -> None:
        if self._active_caption is not None:
            self._active_caption["caption_text_parts"].append(data)
        if self._active_cell is not None:
            self._active_cell["text_parts"].append(data)


def _cell_text(cell: dict[str, Any]) -> str:
    return " ".join(" ".join(cell["text_parts"]).split())


def _parse_tables(html: str) -> list[dict[str, Any]]:
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _TableParser()
    parser.feed(html)
    parser.close()
    return parser.tables


def extract_tables(html: str) -> dict[str, Any]:
    """Extract structured summary details for all <table> elements."""
    raw_tables = _parse_tables(html)
    out = []
    for t in raw_tables:
        caption = " ".join("".join(t["caption_text_parts"]).split())
        row_widths = [r["col_span_total"] for r in t["rows"]]
        out.append({
            "index": t["index"],
            "role": t["role"] or None,
            "nested": t["nested"],
            "nested_table_count": t["nested_table_count"],
            "has_caption": t["has_caption"],
            "caption": caption,
            "aria_label": t["aria_label"] or None,
            "has_thead": t["has_thead"],
            "has_tbody": t["has_tbody"],
            "has_tfoot": t["has_tfoot"],
            "row_count": len(t["rows"]),
            "max_cols": max(row_widths) if row_widths else 0,
            "th_count": len(t["th_cells"]),
            "td_count": len(t["td_cells"]),
        })
    return {"table_count": len(out), "tables": out}


def detect_layout_tables(html: str) -> dict[str, Any]:
    """Identify tables likely used for visual layout rather than data."""
    raw_tables = _parse_tables(html)
    suspected = []
    for t in raw_tables:
        reasons = []
        row_widths = [r["col_span_total"] for r in t["rows"]]
        max_cols = max(row_widths) if row_widths else 0
        if t["role"] in ("presentation", "none"):
            reasons.append("explicit_presentation_role")
        if t["nested_table_count"] > 0:
            reasons.append("contains_nested_table")
        if not t["th_cells"] and not t["has_caption"] and t["td_cells"]:
            reasons.append("no_headers_or_caption")
        if max_cols == 1 and len(t["rows"]) > 1:
            reasons.append("single_column_table")
        is_layout = bool(reasons)
        suspected.append({
            "index": t["index"],
            "likely_layout": is_layout,
            "reasons": reasons,
        })
    return {
        "table_count": len(raw_tables),
        "layout_table_count": sum(1 for s in suspected if s["likely_layout"]),
        "tables": suspected,
    }


def verify_headers_id_map(html: str) -> dict[str, Any]:
    """Check that all td/th headers attribute references resolve to existing th ids."""
    raw_tables = _parse_tables(html)
    broken: list[dict[str, Any]] = []
    checked = 0

    for t in raw_tables:
        th_ids = {c["id"] for c in t["th_cells"] if c["id"]}
        for cell in t["td_cells"] + t["th_cells"]:
            if not cell["headers"]:
                continue
            checked += 1
            missing = [hid for hid in cell["headers"] if hid not in th_ids]
            if missing:
                broken.append({
                    "table_index": t["index"],
                    "cell_tag": cell["tag"],
                    "cell_text": _cell_text(cell)[:40],
                    "missing_header_ids": missing,
                })
    return {
        "table_count": len(raw_tables),
        "cells_with_headers_attr": checked,
        "broken_count": len(broken),
        "all_valid": len(broken) == 0,
        "broken_references": broken,
    }


def audit_table_a11y(html: str) -> dict[str, Any]:
    """Audit all HTML tables for WCAG accessibility and structural semantics."""
    raw_tables = _parse_tables(html)
    findings: list[dict[str, Any]] = []

    for t in raw_tables:
        idx = t["index"]
        if t["role"] in ("presentation", "none"):
            if t["th_cells"] or t["has_caption"]:
                findings.append({"table_index": idx, "severity": "error", "code": "presentation_role_with_semantics", "message": "Table marked role='presentation' should not contain <th> or <caption>"})
            continue

        caption = " ".join("".join(t["caption_text_parts"]).split())
        if not caption and not t["aria_label"] and not t["aria_labelledby"]:
            findings.append({"table_index": idx, "severity": "warning", "code": "missing_caption", "message": "Data table should provide a <caption>, aria-label, or aria-labelledby"})
        if t["rows"] and not t["has_thead"]:
            findings.append({"table_index": idx, "severity": "info", "code": "missing_thead", "message": "Use <thead> to wrap header rows"})
        if t["rows"] and not t["has_tbody"]:
            findings.append({"table_index": idx, "severity": "info", "code": "missing_tbody", "message": "Use <tbody> to wrap data rows"})
        if not t["th_cells"]:
            findings.append({"table_index": idx, "severity": "error", "code": "missing_th_headers", "message": "Data table has no <th> header cells"})

        for th in t["th_cells"]:
            txt = _cell_text(th)
            if not txt:
                findings.append({"table_index": idx, "severity": "warning", "code": "empty_th_cell", "message": "Header cell <th> is empty"})
            if not th["scope"] and not th["id"]:
                findings.append({"table_index": idx, "severity": "warning", "code": "missing_th_scope", "message": f"Header cell '{txt[:30]}' lacks scope ('col'/'row') or id"})
            elif th["scope"] and th["scope"] not in _VALID_SCOPES:
                findings.append({"table_index": idx, "severity": "error", "code": "invalid_th_scope", "message": f"Invalid scope '{th['scope']}'"})

        widths = {r["col_span_total"] for r in t["rows"] if r["col_span_total"] > 0}
        if len(widths) > 1:
            findings.append({"table_index": idx, "severity": "warning", "code": "inconsistent_col_count", "message": f"Rows have inconsistent column counts: {sorted(widths)}"})
        if t["nested_table_count"] > 0:
            findings.append({"table_index": idx, "severity": "warning", "code": "nested_table", "message": "Avoid nesting tables for layout; use CSS Grid/Flexbox"})

    hdr_check = verify_headers_id_map(html)
    for b in hdr_check["broken_references"]:
        findings.append({"table_index": b["table_index"], "severity": "error", "code": "broken_headers_ref", "message": f"headers references missing th id(s): {b['missing_header_ids']}"})

    weights = {"error": 20, "warning": 8, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "table_count": len(raw_tables),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def generate_accessible_table(
    caption: str,
    headers: list[str],
    rows: list[list[Any]],
    row_header_first_col: bool = False,
) -> dict[str, Any]:
    """Generate a clean, accessible HTML <table> snippet."""
    if not str(caption).strip() or not isinstance(headers, list) or not headers:
        raise ValueError("caption and non-empty headers are required")
    if not isinstance(rows, list):
        raise ValueError("rows must be a list of lists")
    lines = [
        "<table>",
        f"  <caption>{html_escape(str(caption).strip())}</caption>",
        "  <thead>",
        "    <tr>",
    ]
    for h in headers:
        lines.append(f'      <th scope="col">{html_escape(str(h))}</th>')
    lines.extend(["    </tr>", "  </thead>", "  <tbody>"])
    for row in rows:
        lines.append("    <tr>")
        for cidx, val in enumerate(row):
            esc = html_escape(str(val))
            if row_header_first_col and cidx == 0:
                lines.append(f'      <th scope="row">{esc}</th>')
            else:
                lines.append(f"      <td>{esc}</td>")
        lines.append("    </tr>")
    lines.extend(["  </tbody>", "</table>"])
    html_out = "\n".join(lines)
    return {
        "html": html_out,
        "audit": audit_table_a11y(html_out),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_tables":
            res = extract_tables(args["html"])
        elif tool_name == "audit_table_a11y":
            res = audit_table_a11y(args["html"])
        elif tool_name == "detect_layout_tables":
            res = detect_layout_tables(args["html"])
        elif tool_name == "verify_headers_id_map":
            res = verify_headers_id_map(args["html"])
        elif tool_name == "generate_accessible_table":
            res = generate_accessible_table(
                caption=str(args["caption"]),
                headers=args["headers"],
                rows=args["rows"],
                row_header_first_col=bool(args.get("row_header_first_col", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML table accessibility auditor")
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
