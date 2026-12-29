"""Tabular Dataset Row/Cell Diff HTML Renderer (表格数据行列级差异高亮渲染器).

Pure Python 3.12 standard-library plugin providing:
- Single/composite primary-key row matching for CSV and JSON tables
- Column-level schema diff and cell-level change detection with numeric deltas
- Numeric delta reconciliation summaries
- Markdown and zero-CDN self-contained HTML diff report rendering
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import html
import io
import json
import sys
from typing import Any

PLUGIN_ID = "superai-table-diff-render"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_tables",
        "description": "Compare two CSV/JSON tables by primary key and emit row/column/cell diffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_data": {"description": "Baseline CSV string or JSON array."},
                "new_data": {"description": "Revised CSV string or JSON array."},
                "key_columns": {"type": "array", "items": {"type": "string"}},
                "source_format": {"type": "string", "enum": ["csv", "json"], "default": "csv"},
            },
            "required": ["old_data", "new_data", "key_columns"],
        },
    },
    {
        "name": "summarize_numeric_deltas",
        "description": "Aggregate numeric deltas across modified cells from a table diff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_data": {"description": "Baseline CSV string or JSON array."},
                "new_data": {"description": "Revised CSV string or JSON array."},
                "key_columns": {"type": "array", "items": {"type": "string"}},
                "source_format": {"type": "string", "enum": ["csv", "json"], "default": "csv"},
            },
            "required": ["old_data", "new_data", "key_columns"],
        },
    },
    {
        "name": "render_table_diff_markdown",
        "description": "Render table diff summary and cell-level changes as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_data": {"description": "Baseline CSV string or JSON array."},
                "new_data": {"description": "Revised CSV string or JSON array."},
                "key_columns": {"type": "array", "items": {"type": "string"}},
                "source_format": {"type": "string", "enum": ["csv", "json"], "default": "csv"},
                "title": {"type": "string", "default": "Table Diff Report"},
            },
            "required": ["old_data", "new_data", "key_columns"],
        },
    },
    {
        "name": "render_table_diff_html",
        "description": "Render a zero-CDN self-contained HTML row/cell diff report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_data": {"description": "Baseline CSV string or JSON array."},
                "new_data": {"description": "Revised CSV string or JSON array."},
                "key_columns": {"type": "array", "items": {"type": "string"}},
                "source_format": {"type": "string", "enum": ["csv", "json"], "default": "csv"},
                "title": {"type": "string", "default": "Table Diff Report"},
                "hide_unchanged": {"type": "boolean", "default": False},
            },
            "required": ["old_data", "new_data", "key_columns"],
        },
    },
]


def _load_table(data: Any, source_format: str) -> tuple[list[str], list[dict[str, str]]]:
    fmt = source_format.lower().strip()
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(str(data).strip()))
        cols = list(reader.fieldnames or [])
        rows = [{str(k): ("" if v is None else str(v).strip()) for k, v in r.items()} for r in reader if any(str(v or "").strip() for v in r.values())]
        return cols, rows
    if fmt == "json":
        parsed = json.loads(data) if isinstance(data, str) else data
        if not isinstance(parsed, list):
            raise ValueError("JSON input must be a list of row objects")
        cols: list[str] = []
        rows: list[dict[str, str]] = []
        for obj in parsed:
            if not isinstance(obj, dict):
                continue
            row: dict[str, str] = {}
            for k, v in obj.items():
                ks = str(k)
                if ks not in cols:
                    cols.append(ks)
                row[ks] = "" if v is None else str(v).strip()
            rows.append(row)
        return cols, rows
    raise ValueError(f"Unsupported source_format: {source_format}")


def _try_float(raw: str) -> float | None:
    s = raw.replace(",", "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _row_key(row: dict[str, str], key_columns: list[str]) -> str:
    return " | ".join(row.get(k, "") for k in key_columns)


def diff_tables(
    old_data: Any,
    new_data: Any,
    key_columns: list[str],
    source_format: str = "csv",
) -> dict[str, Any]:
    """Match rows by primary key and compute column and cell-level diffs."""
    if not key_columns:
        raise ValueError("key_columns must be non-empty")

    old_cols, old_rows = _load_table(old_data, source_format)
    new_cols, new_rows = _load_table(new_data, source_format)
    all_cols = list(old_cols) + [c for c in new_cols if c not in old_cols]
    added_cols = [c for c in new_cols if c not in old_cols]
    removed_cols = [c for c in old_cols if c not in new_cols]

    old_map: dict[str, dict[str, str]] = {}
    new_map: dict[str, dict[str, str]] = {}
    dup_old: list[str] = []
    dup_new: list[str] = []
    ordered_keys: list[str] = []

    for r in old_rows:
        k = _row_key(r, key_columns)
        if k in old_map:
            dup_old.append(k)
        old_map[k] = r
        if k not in ordered_keys:
            ordered_keys.append(k)
    for r in new_rows:
        k = _row_key(r, key_columns)
        if k in new_map:
            dup_new.append(k)
        new_map[k] = r
        if k not in ordered_keys:
            ordered_keys.append(k)

    counts = {"added": 0, "removed": 0, "modified": 0, "unchanged": 0}
    diff_rows: list[dict[str, Any]] = []

    for k in ordered_keys:
        o_row = old_map.get(k)
        n_row = new_map.get(k)
        if o_row is None and n_row is not None:
            counts["added"] += 1
            diff_rows.append({"key": k, "status": "added", "old": {}, "new": n_row, "changes": {}})
        elif n_row is None and o_row is not None:
            counts["removed"] += 1
            diff_rows.append({"key": k, "status": "removed", "old": o_row, "new": {}, "changes": {}})
        elif o_row is not None and n_row is not None:
            changes: dict[str, dict[str, Any]] = {}
            for col in all_cols:
                ov = o_row.get(col, "")
                nv = n_row.get(col, "")
                if ov != nv:
                    entry: dict[str, Any] = {"old": ov, "new": nv}
                    onum, nnum = _try_float(ov), _try_float(nv)
                    if onum is not None and nnum is not None:
                        entry["delta"] = round(nnum - onum, 6)
                    changes[col] = entry
            if changes:
                counts["modified"] += 1
                diff_rows.append({"key": k, "status": "modified", "old": o_row, "new": n_row, "changes": changes})
            else:
                counts["unchanged"] += 1
                diff_rows.append({"key": k, "status": "unchanged", "old": o_row, "new": n_row, "changes": {}})

    return {
        "key_columns": key_columns,
        "columns": all_cols,
        "added_columns": added_cols,
        "removed_columns": removed_cols,
        "duplicate_keys_old": sorted(set(dup_old)),
        "duplicate_keys_new": sorted(set(dup_new)),
        "counts": counts,
        "rows": diff_rows,
    }


def summarize_numeric_deltas(
    old_data: Any,
    new_data: Any,
    key_columns: list[str],
    source_format: str = "csv",
) -> dict[str, Any]:
    """Aggregate numeric delta metrics across modified rows."""
    diff = diff_tables(old_data, new_data, key_columns=key_columns, source_format=source_format)
    buckets: dict[str, list[float]] = defaultdict(list)
    for row in diff["rows"]:
        if row["status"] != "modified":
            continue
        for col, ch in row["changes"].items():
            if "delta" in ch:
                buckets[col].append(float(ch["delta"]))

    summary: dict[str, dict[str, Any]] = {}
    for col, deltas in sorted(buckets.items()):
        summary[col] = {
            "changed_rows": len(deltas),
            "net_delta": round(sum(deltas), 4),
            "min_delta": round(min(deltas), 4),
            "max_delta": round(max(deltas), 4),
        }
    return {"counts": diff["counts"], "numeric_deltas": summary}


def render_table_diff_markdown(
    old_data: Any,
    new_data: Any,
    key_columns: list[str],
    source_format: str = "csv",
    title: str = "Table Diff Report",
) -> dict[str, Any]:
    """Render a concise Markdown summary of row/column/cell differences."""
    diff = diff_tables(old_data, new_data, key_columns=key_columns, source_format=source_format)
    c = diff["counts"]
    lines = [
        f"# {title}",
        "",
        f"- **Added:** `{c['added']}` | **Removed:** `{c['removed']}` | **Modified:** `{c['modified']}` | **Unchanged:** `{c['unchanged']}`",
        "",
        "| Key | Status | Changes |",
        "| --- | --- | --- |",
    ]
    for row in diff["rows"]:
        if row["status"] == "unchanged":
            continue
        if row["status"] == "modified":
            desc = "; ".join(f"`{col}`: `{ch['old']}` -> `{ch['new']}`" for col, ch in row["changes"].items())
        elif row["status"] == "added":
            desc = "New row"
        else:
            desc = "Deleted row"
        lines.append(f"| `{row['key']}` | **{row['status'].upper()}** | {desc} |")
    return {"counts": c, "markdown": "\n".join(lines)}


def render_table_diff_html(
    old_data: Any,
    new_data: Any,
    key_columns: list[str],
    source_format: str = "csv",
    title: str = "Table Diff Report",
    hide_unchanged: bool = False,
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML row/cell diff report."""
    diff = diff_tables(old_data, new_data, key_columns=key_columns, source_format=source_format)
    c = diff["counts"]
    cols = diff["columns"]
    safe_title = html.escape(title)

    head_cells = "<th>Status</th>" + "".join(f"<th>{html.escape(col)}</th>" for col in cols)
    body_rows: list[str] = []

    for row in diff["rows"]:
        st = row["status"]
        if hide_unchanged and st == "unchanged":
            continue
        cells = [f'<td><span class="badge st-{st}">{st.upper()}</span></td>']
        for col in cols:
            if st == "added":
                cells.append(f'<td>{html.escape(row["new"].get(col, ""))}</td>')
            elif st == "removed":
                cells.append(f'<td><del>{html.escape(row["old"].get(col, ""))}</del></td>')
            elif st == "modified" and col in row["changes"]:
                ch = row["changes"][col]
                delta_tag = f' <span class="delta">({ch["delta"]:+g})</span>' if "delta" in ch else ""
                cells.append(f'<td class="cell-mod"><del>{html.escape(ch["old"])}</del> &rarr; <ins>{html.escape(ch["new"])}</ins>{delta_tag}</td>')
            else:
                cells.append(f'<td>{html.escape(row["new"].get(col, row["old"].get(col, "")))}</td>')
        body_rows.append(f'<tr class="row-{st}">{"".join(cells)}</tr>')

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 24px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    h1 { margin: 0 0 12px 0; font-size: 1.5rem; }
    .kpis { display: flex; gap: 12px; margin-bottom: 16px; }
    .kpi { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 14px; font-size: 0.9rem; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.88rem; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }
    th { background: #163a5f; color: #ffffff; }
    .row-added { background: #f0fdf4; }
    .row-removed { background: #fef2f2; }
    .cell-mod { background: #fffbeb; }
    del { background: #fee2e2; color: #991b1b; text-decoration: line-through; padding: 0 2px; }
    ins { background: #dcfce7; color: #166534; text-decoration: none; padding: 0 2px; }
    .delta { font-size: 0.78rem; color: #475569; }
    .badge { display: inline-block; padding: 2px 6px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; color: #ffffff; }
    .st-added { background: #15803d; }
    .st-removed { background: #b91c1c; }
    .st-modified { background: #b45309; }
    .st-unchanged { background: #64748b; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><h1>{safe_title}</h1>"
        f'<div class="kpis">'
        f'<div class="kpi">Added: <strong>{c["added"]}</strong></div>'
        f'<div class="kpi">Removed: <strong>{c["removed"]}</strong></div>'
        f'<div class="kpi">Modified: <strong>{c["modified"]}</strong></div>'
        f'<div class="kpi">Unchanged: <strong>{c["unchanged"]}</strong></div>'
        f"</div>"
        f"<table><thead><tr>{head_cells}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></body></html>"
    )
    return {"counts": c, "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "diff_tables":
        return diff_tables(
            old_data=args.get("old_data", ""),
            new_data=args.get("new_data", ""),
            key_columns=args.get("key_columns", []),
            source_format=args.get("source_format", "csv"),
        )
    if name == "summarize_numeric_deltas":
        return summarize_numeric_deltas(
            old_data=args.get("old_data", ""),
            new_data=args.get("new_data", ""),
            key_columns=args.get("key_columns", []),
            source_format=args.get("source_format", "csv"),
        )
    if name == "render_table_diff_markdown":
        return render_table_diff_markdown(
            old_data=args.get("old_data", ""),
            new_data=args.get("new_data", ""),
            key_columns=args.get("key_columns", []),
            source_format=args.get("source_format", "csv"),
            title=args.get("title", "Table Diff Report"),
        )
    if name == "render_table_diff_html":
        return render_table_diff_html(
            old_data=args.get("old_data", ""),
            new_data=args.get("new_data", ""),
            key_columns=args.get("key_columns", []),
            source_format=args.get("source_format", "csv"),
            title=args.get("title", "Table Diff Report"),
            hide_unchanged=bool(args.get("hide_unchanged", False)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Tabular Dataset Row/Cell Diff HTML Renderer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
