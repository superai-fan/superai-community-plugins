"""Monthly Uptime & SLA Credit Report Engine (superai-status-sla-report).

Pure Python 3.12 standard-library module for merging incident downtime
intervals, subtracting scheduled maintenance windows, computing tiered SLA
service credits, comparing periods, and rendering bilingual Markdown reports.
"""

from __future__ import annotations

import argparse
import calendar
from datetime import datetime, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-status-sla-report"

DEFAULT_CREDIT_TIERS: tuple[dict[str, float], ...] = (
    {"min_uptime_pct": 99.9, "credit_pct": 0.0},
    {"min_uptime_pct": 99.0, "credit_pct": 10.0},
    {"min_uptime_pct": 95.0, "credit_pct": 25.0},
    {"min_uptime_pct": 0.0, "credit_pct": 50.0},
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_net_downtime",
        "description": "Merge overlapping incident intervals and subtract overlapping scheduled maintenance windows per service.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incidents": {"type": "array", "items": {"type": "object"}},
                "maintenance_windows": {"type": "array", "items": {"type": "object"}, "default": []},
            },
            "required": ["incidents"],
        },
    },
    {
        "name": "calculate_sla_credits",
        "description": "Compute SLA credit percentage and USD liability from uptime percentage and tiered credit schedule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "uptime_pct": {"type": "number", "minimum": 0, "maximum": 100},
                "monthly_fee_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "credit_tiers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["uptime_pct"],
        },
    },
    {
        "name": "build_monthly_sla_report",
        "description": "Generate a multi-service monthly SLA uptime and credit report with bilingual Markdown output.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "month": {"type": "string"},
                "services": {"type": "array", "items": {"type": "object"}},
                "incidents": {"type": "array", "items": {"type": "object"}, "default": []},
                "maintenance_windows": {"type": "array", "items": {"type": "object"}, "default": []},
                "credit_tiers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["month", "services"],
        },
    },
    {
        "name": "compare_sla_periods",
        "description": "Compare current-month vs prior-month uptime percentages, net downtime, and credit exposure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_report": {"type": "object"},
                "previous_report": {"type": "object"},
            },
            "required": ["current_report", "previous_report"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _month_minutes(month: str) -> float:
    text = str(month or "").strip()
    parts = text.split("-")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        raise ValueError(f"Invalid month {month!r}; expected YYYY-MM")
    year, mon = int(parts[0]), int(parts[1])
    if not (1 <= mon <= 12):
        raise ValueError(f"Invalid month number in {month!r}")
    days = calendar.monthrange(year, mon)[1]
    return float(days * 1440)


def _merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda p: (p[0], p[1]))
    merged: list[tuple[datetime, datetime]] = [ordered[0]]
    for s_dt, e_dt in ordered[1:]:
        ps, pe = merged[-1]
        if s_dt <= pe:
            merged[-1] = (ps, max(pe, e_dt))
        else:
            merged.append((s_dt, e_dt))
    return merged


def _subtract_intervals(
    base: list[tuple[datetime, datetime]],
    exclusions: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    remaining = list(base)
    for ex_s, ex_e in exclusions:
        nxt: list[tuple[datetime, datetime]] = []
        for bs, be in remaining:
            if ex_e <= bs or ex_s >= be:
                nxt.append((bs, be))
            else:
                if ex_s > bs:
                    nxt.append((bs, ex_s))
                if ex_e < be:
                    nxt.append((ex_e, be))
        remaining = nxt
    return remaining


def compute_net_downtime(
    incidents: list[dict[str, Any]],
    maintenance_windows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Merge incident intervals and subtract overlapping maintenance exclusions."""
    if not isinstance(incidents, list):
        raise ValueError("incidents must be a list")

    inc_by_svc: dict[str, list[tuple[datetime, datetime]]] = {}
    for idx, raw in enumerate(incidents):
        svc = str(raw.get("service", "core")).strip() or "core"
        s_dt = _parse_iso_utc(raw.get("start_at", ""), f"incidents[{idx}].start_at")
        e_dt = _parse_iso_utc(raw.get("end_at", ""), f"incidents[{idx}].end_at")
        if e_dt <= s_dt:
            raise ValueError(f"incidents[{idx}] end_at must be after start_at")
        inc_by_svc.setdefault(svc, []).append((s_dt, e_dt))

    mw_by_svc: dict[str, list[tuple[datetime, datetime]]] = {}
    for idx, raw in enumerate(maintenance_windows or []):
        svc = str(raw.get("service", "core")).strip() or "core"
        s_dt = _parse_iso_utc(raw.get("start_at", ""), f"maintenance_windows[{idx}].start_at")
        e_dt = _parse_iso_utc(raw.get("end_at", ""), f"maintenance_windows[{idx}].end_at")
        if e_dt <= s_dt:
            raise ValueError(f"maintenance_windows[{idx}] end_at must be after start_at")
        mw_by_svc.setdefault(svc, []).append((s_dt, e_dt))

    services_out: dict[str, dict[str, float]] = {}
    for svc, intervals in sorted(inc_by_svc.items()):
        merged_inc = _merge_intervals(intervals)
        gross_min = sum((e - s).total_seconds() / 60.0 for s, e in merged_inc)
        merged_mw = _merge_intervals(mw_by_svc.get(svc, []))
        net_intervals = _subtract_intervals(merged_inc, merged_mw)
        net_min = sum((e - s).total_seconds() / 60.0 for s, e in net_intervals)
        services_out[svc] = {
            "gross_downtime_minutes": round(gross_min, 2),
            "excluded_maintenance_minutes": round(gross_min - net_min, 2),
            "net_downtime_minutes": round(net_min, 2),
        }

    return {"service_count": len(services_out), "services": services_out}


def calculate_sla_credits(
    uptime_pct: float,
    monthly_fee_usd: float = 0.0,
    credit_tiers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Map uptime percentage onto tiered SLA credit percentage and liability."""
    up = float(uptime_pct)
    fee = float(monthly_fee_usd)
    if up < 0.0 or up > 100.0:
        raise ValueError("uptime_pct must be between 0 and 100")
    if fee < 0.0:
        raise ValueError("monthly_fee_usd cannot be negative")

    tiers = sorted(
        [{"min_uptime_pct": float(t["min_uptime_pct"]), "credit_pct": float(t["credit_pct"])} for t in (credit_tiers or DEFAULT_CREDIT_TIERS)],
        key=lambda r: -r["min_uptime_pct"],
    )
    credit_pct = tiers[-1]["credit_pct"] if tiers else 0.0
    for tier in tiers:
        if up >= tier["min_uptime_pct"]:
            credit_pct = tier["credit_pct"]
            break

    credit_usd = round(fee * credit_pct / 100.0, 2)
    return {
        "uptime_pct": round(up, 4),
        "monthly_fee_usd": round(fee, 2),
        "credit_pct": credit_pct,
        "credit_usd": credit_usd,
    }


def build_monthly_sla_report(
    month: str,
    services: list[dict[str, Any]],
    incidents: list[dict[str, Any]] | None = None,
    maintenance_windows: list[dict[str, Any]] | None = None,
    credit_tiers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate a multi-service monthly SLA uptime and credit Markdown report."""
    if not isinstance(services, list) or not services:
        raise ValueError("services must be a non-empty list")
    total_min = _month_minutes(month)
    downtime = compute_net_downtime(incidents or [], maintenance_windows=maintenance_windows)

    rows: list[dict[str, Any]] = []
    total_credits_usd = 0.0
    total_net_down = 0.0
    breach_count = 0

    for svc in services:
        name = str(svc.get("name", "")).strip()
        if not name:
            raise ValueError("service.name must be non-empty")
        fee = float(svc.get("monthly_fee_usd", 0.0))
        target = float(svc.get("target_sla_pct", 99.9))
        dt_row = downtime["services"].get(name, {"gross_downtime_minutes": 0.0, "excluded_maintenance_minutes": 0.0, "net_downtime_minutes": 0.0})
        net_min = dt_row["net_downtime_minutes"]
        uptime_pct = round(max(0.0, (total_min - net_min) / total_min * 100.0), 4)
        credit = calculate_sla_credits(uptime_pct, monthly_fee_usd=fee, credit_tiers=credit_tiers)
        sla_met = uptime_pct >= target
        if not sla_met:
            breach_count += 1
        total_credits_usd += credit["credit_usd"]
        total_net_down += net_min
        rows.append(
            {
                "service": name,
                "target_sla_pct": target,
                "uptime_pct": uptime_pct,
                "sla_met": sla_met,
                "gross_downtime_minutes": dt_row["gross_downtime_minutes"],
                "excluded_maintenance_minutes": dt_row["excluded_maintenance_minutes"],
                "net_downtime_minutes": net_min,
                "credit_pct": credit["credit_pct"],
                "credit_usd": credit["credit_usd"],
            }
        )

    avg_uptime = round(sum(r["uptime_pct"] for r in rows) / len(rows), 4)
    md = [
        f"# Monthly SLA & Credit Report / 月度可用性报表 ({month})",
        "",
        f"- **Month Window**: {total_min:.0f} minutes",
        f"- **Average Uptime / 平均可用率**: {avg_uptime:.4f}%",
        f"- **SLA Breaches / 违约服务数**: {breach_count}",
        f"- **Total Credit Liability / 预计赔付总额**: ${total_credits_usd:.2f}",
        "",
        "| Service | Target | Uptime | Net Down (m) | Excluded (m) | Credit % | Credit ($) | Met |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        md.append(
            f"| {r['service']} | {r['target_sla_pct']:.2f}% | {r['uptime_pct']:.4f}% | "
            f"{r['net_downtime_minutes']:.1f} | {r['excluded_maintenance_minutes']:.1f} | "
            f"{r['credit_pct']:.1f}% | ${r['credit_usd']:.2f} | {'YES' if r['sla_met'] else 'NO'} |"
        )

    return {
        "month": month,
        "month_minutes": total_min,
        "average_uptime_pct": avg_uptime,
        "breach_count": breach_count,
        "total_net_downtime_minutes": round(total_net_down, 2),
        "total_credit_usd": round(total_credits_usd, 2),
        "services": rows,
        "markdown_report": "\n".join(md),
    }


def compare_sla_periods(
    current_report: dict[str, Any],
    previous_report: dict[str, Any],
) -> dict[str, Any]:
    """Compare current-month vs prior-month SLA uptime and credit liability."""
    cur_up = float(current_report.get("average_uptime_pct", 100.0))
    prev_up = float(previous_report.get("average_uptime_pct", 100.0))
    cur_down = float(current_report.get("total_net_downtime_minutes", 0.0))
    prev_down = float(previous_report.get("total_net_downtime_minutes", 0.0))
    cur_cred = float(current_report.get("total_credit_usd", 0.0))
    prev_cred = float(previous_report.get("total_credit_usd", 0.0))

    delta_up = round(cur_up - prev_up, 4)
    trend = "improved" if delta_up > 0 else ("regressed" if delta_up < 0 else "flat")
    return {
        "current_month": current_report.get("month"),
        "previous_month": previous_report.get("month"),
        "uptime_delta_pct": delta_up,
        "downtime_delta_minutes": round(cur_down - prev_down, 2),
        "credit_delta_usd": round(cur_cred - prev_cred, 2),
        "trend": trend,
    }


TOOL_HANDLERS = {
    "compute_net_downtime": compute_net_downtime,
    "calculate_sla_credits": calculate_sla_credits,
    "build_monthly_sla_report": build_monthly_sla_report,
    "compare_sla_periods": compare_sla_periods,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monthly Uptime & SLA Credit Report Engine CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
