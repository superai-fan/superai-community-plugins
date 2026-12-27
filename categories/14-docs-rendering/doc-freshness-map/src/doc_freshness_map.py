"""Docs Review-Date & Ownership Decay Map (技术文档评审到期与维护归属看板).

Pure Python 3.12 standard-library plugin providing:
- Review-date, TTL, and ownership auditing with traffic-weighted decay scores
- Capacity-capped quarterly/weekly refresh schedule planning
- Per-owner freshness and at-risk traffic aggregation
- Zero-CDN self-contained HTML freshness dashboard rendering
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, timedelta
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-doc-freshness-map"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_doc_freshness",
        "description": "Audit docs for review staleness, owner gaps, and traffic-weighted decay priority.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string", "description": "Optional YYYY-MM-DD date."},
                "due_soon_days": {"type": "integer", "default": 30},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "build_refresh_schedule",
        "description": "Assign stale and due-soon docs into capacity-capped weekly refresh batches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
                "docs_per_week": {"type": "integer", "default": 3},
                "due_soon_days": {"type": "integer", "default": 30},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "summarize_owner_decay",
        "description": "Aggregate freshness rates, stale counts, and at-risk views per owner.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "reference_date": {"type": "string"},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "render_freshness_html",
        "description": "Render a zero-CDN self-contained HTML doc freshness dashboard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Docs Freshness Dashboard"},
                "reference_date": {"type": "string"},
            },
            "required": ["docs"],
        },
    },
]


def _parse_date(raw: Any) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw).strip()[:10])
    except ValueError:
        return None


def audit_doc_freshness(
    docs: list[dict[str, Any]],
    reference_date: str | None = None,
    due_soon_days: int = 30,
) -> dict[str, Any]:
    """Audit docs for staleness, missing owners, and traffic-weighted decay priority."""
    if not isinstance(docs, list) or not docs:
        raise ValueError("docs must be a non-empty list")
    ref_day = _parse_date(reference_date) or date.today()

    evaluated: list[dict[str, Any]] = []
    counts = {"fresh": 0, "due_soon": 0, "stale": 0, "missing_date": 0}
    unowned_count = 0
    total_views = 0
    stale_views = 0

    for idx, d in enumerate(docs, start=1):
        path = str(d.get("path") or f"doc-{idx}.md").strip()
        title = str(d.get("title") or path).strip()
        owner = str(d.get("owner", "")).strip()
        ttl = max(1, int(d.get("ttl_days", 180)))
        views = max(0, int(d.get("monthly_views", 0)))
        last_rev = _parse_date(d.get("last_reviewed"))
        total_views += views

        if not owner:
            unowned_count += 1

        if last_rev is None:
            status = "missing_date"
            age_days = None
            days_remaining = None
            overdue_factor = 1.5
            next_due = ""
        else:
            age_days = (ref_day - last_rev).days
            due_date = last_rev + timedelta(days=ttl)
            days_remaining = (due_date - ref_day).days
            next_due = due_date.isoformat()
            if days_remaining < 0:
                status = "stale"
                overdue_factor = 1.0 + min(2.0, abs(days_remaining) / ttl)
            elif days_remaining <= due_soon_days:
                status = "due_soon"
                overdue_factor = 0.65
            else:
                status = "fresh"
                overdue_factor = 0.1

        counts[status] += 1
        if status in ("stale", "missing_date"):
            stale_views += views

        owner_penalty = 1.3 if not owner else 1.0
        priority_score = round(math.log10(views + 10.0) * overdue_factor * owner_penalty * 20.0, 2)

        evaluated.append(
            {
                "path": path,
                "title": title,
                "owner": owner or "UNOWNED",
                "last_reviewed": last_rev.isoformat() if last_rev else "",
                "ttl_days": ttl,
                "next_due": next_due,
                "age_days": age_days,
                "days_remaining": days_remaining,
                "monthly_views": views,
                "status": status,
                "priority_score": priority_score,
            }
        )

    evaluated.sort(key=lambda r: r["priority_score"], reverse=True)
    fresh_pct = round((counts["fresh"] / len(docs)) * 100.0, 1)
    at_risk_pct = round((stale_views / total_views) * 100.0, 1) if total_views > 0 else 0.0

    return {
        "reference_date": ref_day.isoformat(),
        "doc_count": len(docs),
        "fresh_pct": fresh_pct,
        "unowned_count": unowned_count,
        "traffic_at_risk_pct": at_risk_pct,
        "counts": counts,
        "docs": evaluated,
    }


def build_refresh_schedule(
    docs: list[dict[str, Any]],
    reference_date: str | None = None,
    docs_per_week: int = 3,
    due_soon_days: int = 30,
) -> dict[str, Any]:
    """Assign stale and due-soon docs into capacity-capped weekly refresh batches."""
    if docs_per_week <= 0:
        raise ValueError("docs_per_week must be positive")
    audit = audit_doc_freshness(docs, reference_date=reference_date, due_soon_days=due_soon_days)
    queue = [d for d in audit["docs"] if d["status"] in ("stale", "missing_date", "due_soon")]
    ref_day = date.fromisoformat(audit["reference_date"])

    batches: list[dict[str, Any]] = []
    for i in range(0, len(queue), docs_per_week):
        week_idx = (i // docs_per_week) + 1
        week_start = ref_day + timedelta(days=(week_idx - 1) * 7)
        chunk = queue[i : i + docs_per_week]
        batches.append(
            {
                "week": week_idx,
                "week_start": week_start.isoformat(),
                "quarter": f"{week_start.year}-Q{((week_start.month - 1) // 3) + 1}",
                "count": len(chunk),
                "items": [{"path": c["path"], "owner": c["owner"], "status": c["status"], "priority_score": c["priority_score"]} for c in chunk],
            }
        )

    return {
        "reference_date": audit["reference_date"],
        "queued_count": len(queue),
        "weeks_needed": len(batches),
        "docs_per_week": docs_per_week,
        "batches": batches,
    }


def summarize_owner_decay(
    docs: list[dict[str, Any]],
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Aggregate freshness percentages and at-risk traffic per owner."""
    audit = audit_doc_freshness(docs, reference_date=reference_date)
    buckets: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "fresh": 0, "due_soon": 0, "stale": 0, "missing_date": 0, "views_at_risk": 0}
    )
    for d in audit["docs"]:
        b = buckets[d["owner"]]
        b["total"] += 1
        b[d["status"]] += 1
        if d["status"] in ("stale", "missing_date"):
            b["views_at_risk"] += d["monthly_views"]

    owners: list[dict[str, Any]] = []
    for owner, stats in sorted(buckets.items(), key=lambda kv: (kv[1]["stale"] + kv[1]["missing_date"], kv[1]["views_at_risk"]), reverse=True):
        owners.append(
            {
                "owner": owner,
                "total": stats["total"],
                "fresh": stats["fresh"],
                "stale_or_missing": stats["stale"] + stats["missing_date"],
                "fresh_pct": round((stats["fresh"] / stats["total"]) * 100.0, 1),
                "views_at_risk": stats["views_at_risk"],
            }
        )
    return {"reference_date": audit["reference_date"], "owner_count": len(owners), "owners": owners}


def render_freshness_html(
    docs: list[dict[str, Any]],
    title: str = "Docs Freshness Dashboard",
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML documentation freshness dashboard."""
    audit = audit_doc_freshness(docs, reference_date=reference_date)
    safe_title = html.escape(title)
    rows_html = "".join(
        "<tr>"
        f"<td><code>{html.escape(d['path'])}</code></td>"
        f"<td>{html.escape(d['owner'])}</td>"
        f"<td>{html.escape(d['last_reviewed'] or '-')}</td>"
        f"<td>{html.escape(d['next_due'] or '-')}</td>"
        f'<td class="num">{d["monthly_views"]:,}</td>'
        f'<td><span class="badge st-{d["status"]}">{d["status"].upper()}</span></td>'
        f'<td class="num">{d["priority_score"]:.1f}</td>'
        "</tr>"
        for d in audit["docs"]
    )
    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    .wrap { max-width: 980px; margin: 0 auto; }
    h1 { margin: 0 0 14px 0; font-size: 1.55rem; color: #163a5f; }
    .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 18px; }
    .kpi { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px 16px; }
    .kpi .v { font-size: 1.4rem; font-weight: 700; color: #163a5f; }
    .kpi .l { font-size: 0.78rem; color: #64748b; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.88rem; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }
    th { background: #163a5f; color: #ffffff; }
    .num { text-align: right; font-variant-numeric: tabular-nums; }
    .badge { display: inline-block; padding: 2px 6px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; color: #ffffff; }
    .st-fresh { background: #15803d; }
    .st-due_soon { background: #b45309; }
    .st-stale { background: #b91c1c; }
    .st-missing_date { background: #7c3aed; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><div class=\"wrap\"><h1>{safe_title}</h1>"
        '<div class="kpis">'
        f'<div class="kpi"><div class="v">{audit["doc_count"]}</div><div class="l">Total Docs</div></div>'
        f'<div class="kpi"><div class="v">{audit["fresh_pct"]}%</div><div class="l">Fresh Rate</div></div>'
        f'<div class="kpi"><div class="v">{audit["counts"]["stale"]}</div><div class="l">Stale Docs</div></div>'
        f'<div class="kpi"><div class="v">{audit["traffic_at_risk_pct"]}%</div><div class="l">Traffic At Risk</div></div>'
        "</div>"
        "<table><thead><tr><th>Path</th><th>Owner</th><th>Last Reviewed</th><th>Next Due</th><th class=\"num\">Views/mo</th><th>Status</th><th class=\"num\">Priority</th></tr></thead>"
        f"<tbody>{rows_html}</tbody></table></div></body></html>"
    )
    return {"doc_count": audit["doc_count"], "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "audit_doc_freshness":
        return audit_doc_freshness(
            docs=args.get("docs", []),
            reference_date=args.get("reference_date"),
            due_soon_days=int(args.get("due_soon_days", 30)),
        )
    if name == "build_refresh_schedule":
        return build_refresh_schedule(
            docs=args.get("docs", []),
            reference_date=args.get("reference_date"),
            docs_per_week=int(args.get("docs_per_week", 3)),
            due_soon_days=int(args.get("due_soon_days", 30)),
        )
    if name == "summarize_owner_decay":
        return summarize_owner_decay(docs=args.get("docs", []), reference_date=args.get("reference_date"))
    if name == "render_freshness_html":
        return render_freshness_html(
            docs=args.get("docs", []),
            title=args.get("title", "Docs Freshness Dashboard"),
            reference_date=args.get("reference_date"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Docs Review-Date & Ownership Decay Map CLI")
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
