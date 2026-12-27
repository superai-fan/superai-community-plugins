"""Convert CSV or JSON records into printable zero-CDN HTML summary cards."""

from __future__ import annotations

import argparse
from collections import OrderedDict
import csv
import html
import io
import json
import sys
from typing import Any

PLUGIN_ID = "superai-csv-report-cards"

_STATUS_COLORS: dict[str, tuple[str, str]] = {
    "ok": ("#dcfce7", "#166534"),
    "pass": ("#dcfce7", "#166534"),
    "done": ("#dcfce7", "#166534"),
    "active": ("#dbeafe", "#1e40af"),
    "warn": ("#fef3c7", "#92400e"),
    "warning": ("#fef3c7", "#92400e"),
    "pending": ("#fef3c7", "#92400e"),
    "fail": ("#fee2e2", "#991b1b"),
    "error": ("#fee2e2", "#991b1b"),
    "blocked": ("#fee2e2", "#991b1b"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_tabular_records",
        "description": "Parse CSV text or JSON records and detect column names and numeric fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "records": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "render_report_cards_html",
        "description": "Render structured CSV/JSON rows as responsive zero-CDN printable HTML cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "records": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "title_field": {"type": "string"},
                "status_field": {"type": "string"},
                "group_field": {"type": "string"},
                "kpi_fields": {"type": "array", "items": {"type": "string"}},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
        },
    },
    {
        "name": "render_report_cards_markdown",
        "description": "Render structured CSV/JSON records as a grouped Markdown card summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "records": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "title_field": {"type": "string"},
                "group_field": {"type": "string"},
            },
        },
    },
    {
        "name": "summarize_card_kpis",
        "description": "Compute record count, group counts, and numeric stats across specified KPI fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "records": {"type": "array", "items": {"type": "object"}},
                "group_field": {"type": "string"},
                "kpi_fields": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
]


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    raw = str(val).strip().replace(",", "")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _load_records(csv_text: str | None = None, records: list[dict[str, Any]] | None = None) -> tuple[list[str], list[dict[str, Any]]]:
    if records is not None:
        if not isinstance(records, list):
            raise ValueError("records must be a list")
        cols: list[str] = []
        seen: set[str] = set()
        norm: list[dict[str, Any]] = []
        for idx, rec in enumerate(records):
            if not isinstance(rec, dict):
                raise ValueError(f"record at index {idx} must be a dict")
            for k in rec.keys():
                ks = str(k)
                if ks not in seen:
                    seen.add(ks)
                    cols.append(ks)
            norm.append({str(k): v for k, v in rec.items()})
        return cols, norm
    if csv_text is not None:
        if not isinstance(csv_text, str):
            raise ValueError("csv_text must be a string")
        text = csv_text.strip()
        if not text:
            return [], []
        reader = csv.DictReader(io.StringIO(text))
        cols = [str(c).strip() for c in (reader.fieldnames or []) if c is not None]
        norm = [{str(k).strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k is not None} for row in reader]
        return cols, norm
    raise ValueError("Provide either csv_text or records")


def parse_tabular_records(
    csv_text: str | None = None,
    records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Parse CSV or JSON records and detect numeric columns."""
    cols, rows = _load_records(csv_text=csv_text, records=records)
    numeric_cols: list[str] = []
    for col in cols:
        vals = [r.get(col) for r in rows if r.get(col) not in (None, "")]
        if vals and all(_to_float(v) is not None for v in vals):
            numeric_cols.append(col)
    return {
        "row_count": len(rows),
        "columns": cols,
        "numeric_columns": numeric_cols,
        "records": rows,
    }


def summarize_card_kpis(
    csv_text: str | None = None,
    records: list[dict[str, Any]] | None = None,
    group_field: str | None = None,
    kpi_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Compute counts, group breakdown, and numeric KPI aggregations."""
    cols, rows = _load_records(csv_text=csv_text, records=records)
    targets = kpi_fields or [
        c for c in cols
        if rows and all(_to_float(r.get(c)) is not None for r in rows if r.get(c) not in (None, ""))
        and any(r.get(c) not in (None, "") for r in rows)
    ]
    kpis: dict[str, dict[str, float]] = {}
    for field in targets:
        nums = [n for n in (_to_float(r.get(field)) for r in rows) if n is not None]
        if nums:
            kpis[field] = {
                "count": float(len(nums)),
                "sum": round(sum(nums), 2),
                "avg": round(sum(nums) / len(nums), 2),
                "min": round(min(nums), 2),
                "max": round(max(nums), 2),
            }

    groups: dict[str, int] = {}
    if group_field:
        for r in rows:
            g = str(r.get(group_field) or "Ungrouped")
            groups[g] = groups.get(g, 0) + 1

    return {
        "row_count": len(rows),
        "groups": groups,
        "kpis": kpis,
    }


def render_report_cards_html(
    csv_text: str | None = None,
    records: list[dict[str, Any]] | None = None,
    title: str = "Summary Report Cards",
    title_field: str | None = None,
    status_field: str | None = None,
    group_field: str | None = None,
    kpi_fields: list[str] | None = None,
    theme: str = "light",
) -> dict[str, Any]:
    """Compile records into a standalone zero-CDN printable HTML card report."""
    if theme not in ("light", "dark"):
        raise ValueError(f"Unsupported theme: {theme}")
    cols, rows = _load_records(csv_text=csv_text, records=records)
    esc = html.escape
    t_field = title_field or (cols[0] if cols else "")
    kpis = [str(k) for k in (kpi_fields or []) if str(k) in cols]

    bg = "#0f172a" if theme == "dark" else "#f8fafc"
    card_bg = "#1e293b" if theme == "dark" else "#ffffff"
    fg = "#f8fafc" if theme == "dark" else "#0f172a"
    muted = "#94a3b8" if theme == "dark" else "#475569"
    border = "#334155" if theme == "dark" else "#cbd5e1"

    grouped: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for r in rows:
        gname = str(r.get(group_field) or "Ungrouped") if group_field else "All Records"
        grouped.setdefault(gname, []).append(r)

    css = (
        f"body{{margin:0;padding:24px;background:{bg};color:{fg};font-family:system-ui,sans-serif}}"
        f".grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px}}"
        f".card{{background:{card_bg};border:1px solid {border};border-radius:10px;padding:14px;break-inside:avoid;page-break-inside:avoid}}"
        f".badge{{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700}}"
        f".kpis{{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}}"
        f".kpi{{background:{bg};border:1px solid {border};border-radius:6px;padding:4px 8px;font-size:11px}}"
        f".meta{{margin:0;padding:0;list-style:none;font-size:12px;color:{muted}}}"
        f"@media print{{body{{background:#ffffff;color:#0f172a;padding:8px}}.card{{border:1px solid #94a3b8}}}}"
    )

    sections: list[str] = []
    for gname, items in grouped.items():
        cards_html: list[str] = []
        for idx, rec in enumerate(items, start=1):
            heading = str(rec.get(t_field) or f"Record {idx}") if t_field else f"Record {idx}"
            badge_html = ""
            if status_field and rec.get(status_field) not in (None, ""):
                sval = str(rec[status_field])
                s_bg, s_fg = _STATUS_COLORS.get(sval.strip().lower(), ("#e2e8f0", "#334155"))
                badge_html = f'<span class="badge" style="background:{s_bg};color:{s_fg}">{esc(sval)}</span>'
            kpi_html = ""
            if kpis:
                chips = [
                    f'<span class="kpi"><strong>{esc(k)}:</strong> {esc(str(rec.get(k, "-")))}</span>'
                    for k in kpis
                ]
                kpi_html = f'<div class="kpis">{"".join(chips)}</div>'
            skip = {t_field, status_field, group_field} | set(kpis)
            details = [
                f"<li><strong>{esc(c)}:</strong> {esc(str(rec.get(c, '')))}</li>"
                for c in cols
                if c not in skip and rec.get(c) not in (None, "")
            ]
            meta_html = f'<ul class="meta">{"".join(details)}</ul>' if details else ""
            cards_html.append(
                f'<article class="card">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px">'
                f'<h3 style="margin:0;font-size:15px">{esc(heading)}</h3>{badge_html}</div>'
                f"{kpi_html}{meta_html}</article>"
            )
        head = f'<h2 style="font-size:16px;margin:18px 0 10px 0">{esc(gname)} ({len(items)})</h2>' if group_field else ""
        sections.append(f'{head}<div class="grid">{"".join(cards_html)}</div>')

    empty_note = f'<p style="color:{muted}">No records provided.</p>' if not rows else ""
    doc = (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{esc(title)}</title><style>{css}</style></head>"
        f'<body><header style="margin-bottom:16px">'
        f'<h1 style="margin:0;font-size:22px">{esc(title)}</h1>'
        f'<p style="margin:4px 0 0 0;font-size:12px;color:{muted}">{len(rows)} records</p></header>'
        f"{empty_note}{''.join(sections)}</body></html>"
    )
    return {
        "card_count": len(rows),
        "group_count": len(grouped),
        "theme": theme,
        "html": doc,
    }


def render_report_cards_markdown(
    csv_text: str | None = None,
    records: list[dict[str, Any]] | None = None,
    title: str = "Summary Report Cards",
    title_field: str | None = None,
    group_field: str | None = None,
) -> dict[str, Any]:
    """Emit a grouped Markdown card summary view."""
    cols, rows = _load_records(csv_text=csv_text, records=records)
    t_field = title_field or (cols[0] if cols else "")
    grouped: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for r in rows:
        gname = str(r.get(group_field) or "Ungrouped") if group_field else "All Records"
        grouped.setdefault(gname, []).append(r)

    lines = [f"# {title}", ""]
    for gname, items in grouped.items():
        if group_field:
            lines.extend([f"## {gname} ({len(items)})", ""])
        for idx, rec in enumerate(items, start=1):
            heading = str(rec.get(t_field) or f"Record {idx}") if t_field else f"Record {idx}"
            details = [f"{c}={rec[c]}" for c in cols if c != t_field and c != group_field and rec.get(c) not in (None, "")]
            suffix = f" — {', '.join(details)}" if details else ""
            lines.append(f"- **{heading}**{suffix}")
        lines.append("")
    return {"card_count": len(rows), "markdown": "\n".join(lines).rstrip() + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "parse_tabular_records":
        return parse_tabular_records(csv_text=args.get("csv_text"), records=args.get("records"))
    if name == "render_report_cards_html":
        return render_report_cards_html(
            csv_text=args.get("csv_text"),
            records=args.get("records"),
            title=str(args.get("title", "Summary Report Cards")),
            title_field=args.get("title_field"),
            status_field=args.get("status_field"),
            group_field=args.get("group_field"),
            kpi_fields=args.get("kpi_fields"),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_report_cards_markdown":
        return render_report_cards_markdown(
            csv_text=args.get("csv_text"),
            records=args.get("records"),
            title=str(args.get("title", "Summary Report Cards")),
            title_field=args.get("title_field"),
            group_field=args.get("group_field"),
        )
    if name == "summarize_card_kpis":
        return summarize_card_kpis(
            csv_text=args.get("csv_text"),
            records=args.get("records"),
            group_field=args.get("group_field"),
            kpi_fields=args.get("kpi_fields"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSV/JSON printable report cards CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
