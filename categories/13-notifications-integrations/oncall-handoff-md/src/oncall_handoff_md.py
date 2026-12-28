"""Weekly On-Call Summary & Escalation Doc Generator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-oncall-handoff-md"

FATIGUE_PAGE_THRESHOLD = 15
FATIGUE_OFF_HOURS_THRESHOLD = 6


def _normalize_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(pages, list):
        raise ValueError("pages must be a list.")
    normalized: list[dict[str, Any]] = []
    for idx, entry in enumerate(pages):
        if not isinstance(entry, dict):
            raise ValueError(f"Page entry {idx} must be an object.")
        normalized.append(
            {
                "id": str(entry.get("id", f"P-{idx + 1}")).strip(),
                "service": str(entry.get("service", "unknown")).strip().lower() or "unknown",
                "severity": str(entry.get("severity", "sev3")).strip().lower(),
                "off_hours": bool(entry.get("off_hours", False)),
                "escalated": bool(entry.get("escalated", False)),
                "false_positive": bool(entry.get("false_positive", False)),
                "ack_minutes": entry.get("ack_minutes"),
                "status": str(entry.get("status", "resolved")).strip().lower(),
                "summary": str(entry.get("summary", "")).strip(),
            }
        )
    return normalized


def compute_shift_metrics(
    pages: list[dict[str, Any]],
    fatigue_page_limit: int = FATIGUE_PAGE_THRESHOLD,
    off_hours_limit: int = FATIGUE_OFF_HOURS_THRESHOLD,
) -> dict[str, Any]:
    """Compute weekly on-call load, escalation rate, MTTA, and fatigue indicators."""
    if fatigue_page_limit < 1 or off_hours_limit < 1:
        raise ValueError("Fatigue thresholds must be positive.")
    items = _normalize_pages(pages)
    total = len(items)
    if total == 0:
        return {
            "total_pages": 0,
            "off_hours_pages": 0,
            "off_hours_pct": 0.0,
            "escalated_count": 0,
            "escalation_rate_pct": 0.0,
            "false_positive_count": 0,
            "false_positive_pct": 0.0,
            "mtta_minutes": None,
            "p90_ack_minutes": None,
            "by_severity": {},
            "top_services": [],
            "fatigue_risk": "low",
            "fatigue_flags": [],
        }

    off_hours = sum(1 for p in items if p["off_hours"])
    escalated = sum(1 for p in items if p["escalated"])
    false_pos = sum(1 for p in items if p["false_positive"])
    ack_vals = sorted(float(p["ack_minutes"]) for p in items if p["ack_minutes"] is not None)
    mtta = round(statistics.mean(ack_vals), 2) if ack_vals else None
    p90_ack = None
    if ack_vals:
        idx = min(len(ack_vals) - 1, max(0, int(round(0.9 * (len(ack_vals) - 1)))))
        p90_ack = round(ack_vals[idx], 2)

    sev_counts = Counter(p["severity"] for p in items)
    svc_counts = Counter(p["service"] for p in items)
    top_services = [
        {"service": svc, "page_count": cnt}
        for svc, cnt in svc_counts.most_common(5)
    ]

    fatigue_flags: list[str] = []
    if total >= fatigue_page_limit:
        fatigue_flags.append(f"High total volume: {total} pages (>= {fatigue_page_limit}).")
    if off_hours >= off_hours_limit:
        fatigue_flags.append(f"High off-hours load: {off_hours} pages (>= {off_hours_limit}).")
    if total >= 5 and (false_pos / total) >= 0.30:
        fatigue_flags.append(f"Noisy alerts: {round((false_pos / total) * 100, 1)}% false positives.")

    if len(fatigue_flags) >= 2:
        fatigue_risk = "high"
    elif fatigue_flags:
        fatigue_risk = "medium"
    else:
        fatigue_risk = "low"

    return {
        "total_pages": total,
        "off_hours_pages": off_hours,
        "off_hours_pct": round((off_hours / total) * 100.0, 2),
        "escalated_count": escalated,
        "escalation_rate_pct": round((escalated / total) * 100.0, 2),
        "false_positive_count": false_pos,
        "false_positive_pct": round((false_pos / total) * 100.0, 2),
        "mtta_minutes": mtta,
        "p90_ack_minutes": p90_ack,
        "by_severity": dict(sorted(sev_counts.items())),
        "top_services": top_services,
        "fatigue_risk": fatigue_risk,
        "fatigue_flags": fatigue_flags,
    }


def build_carryover_checklist(
    open_incidents: list[dict[str, Any]] | None = None,
    active_silences: list[dict[str, Any]] | None = None,
    risks: list[str] | None = None,
) -> dict[str, Any]:
    """Build a prioritized handoff checklist for the incoming on-call responder."""
    checklist: list[dict[str, str]] = []
    for inc in open_incidents or []:
        sev = str(inc.get("severity", "sev3")).strip().lower()
        iid = str(inc.get("id", "INC")).strip()
        summary = str(inc.get("summary", "Monitor status")).strip()
        prio = "P0" if sev in ("sev0", "sev1", "critical") else ("P1" if sev in ("sev2", "high") else "P2")
        checklist.append(
            {
                "priority": prio,
                "category": "open_incident",
                "item": f"[{iid}] ({sev.upper()}) {summary}",
            }
        )
    for sil in active_silences or []:
        sid = str(sil.get("id", "SIL")).strip()
        scope = str(sil.get("scope", "unspecified")).strip()
        expires = str(sil.get("expires_at", "unknown")).strip()
        checklist.append(
            {
                "priority": "P1",
                "category": "active_silence",
                "item": f"Review silence `{sid}` (scope: {scope}, expires: {expires}).",
            }
        )
    for risk in risks or []:
        text = str(risk).strip()
        if text:
            checklist.append(
                {
                    "priority": "P2",
                    "category": "watch_risk",
                    "item": text,
                }
            )
    order = {"P0": 0, "P1": 1, "P2": 2}
    checklist.sort(key=lambda x: (order.get(x["priority"], 9), x["category"], x["item"]))
    return {
        "item_count": len(checklist),
        "p0_count": sum(1 for c in checklist if c["priority"] == "P0"),
        "checklist": checklist,
    }


def render_engineer_handoff_md(
    week_label: str,
    outgoing: str,
    incoming: str,
    pages: list[dict[str, Any]],
    open_incidents: list[dict[str, Any]] | None = None,
    active_silences: list[dict[str, Any]] | None = None,
    risks: list[str] | None = None,
) -> dict[str, Any]:
    """Render a bilingual Markdown handoff document for incoming on-call engineers."""
    if not week_label.strip() or not outgoing.strip() or not incoming.strip():
        raise ValueError("week_label, outgoing, and incoming must be non-empty.")
    metrics = compute_shift_metrics(pages)
    carryover = build_carryover_checklist(open_incidents, active_silences, risks)

    lines = [
        f"# On-Call Handoff / 值班交接简报 — {week_label}",
        "",
        f"- **Outgoing / 交班**: `{outgoing}`",
        f"- **Incoming / 接班**: `{incoming}`",
        f"- **Total Pages / 告警总数**: {metrics['total_pages']} (off-hours: {metrics['off_hours_pages']} / {metrics['off_hours_pct']}%)",
        f"- **Escalations / 升级数**: {metrics['escalated_count']} ({metrics['escalation_rate_pct']}%)",
        f"- **MTTA / 平均响应**: {metrics['mtta_minutes']} min (p90: {metrics['p90_ack_minutes']} min)",
        f"- **Fatigue Risk / 疲劳风险**: `{metrics['fatigue_risk']}`",
        "",
        "## Noisy Services / 高频告警服务",
        "",
    ]
    if metrics["top_services"]:
        for row in metrics["top_services"]:
            lines.append(f"- `{row['service']}`: {row['page_count']} page(s)")
    else:
        lines.append("- None / 无")

    lines.extend(["", "## Carryover Checklist / 遗留交接清单", ""])
    if carryover["checklist"]:
        for item in carryover["checklist"]:
            lines.append(f"- [ ] **[{item['priority']}]** {item['item']}")
    else:
        lines.append("- [x] Clean handoff — no open incidents or silences. / 清洁交接，无遗留项。")

    if metrics["fatigue_flags"]:
        lines.extend(["", "## Fatigue Alerts / 疲劳预警", ""])
        for flag in metrics["fatigue_flags"]:
            lines.append(f"- {flag}")

    return {
        "week_label": week_label,
        "fatigue_risk": metrics["fatigue_risk"],
        "carryover_count": carryover["item_count"],
        "markdown": "\n".join(lines),
    }


def render_executive_digest_md(
    week_label: str,
    team_name: str,
    pages: list[dict[str, Any]],
    sla_target_pct: float = 99.9,
    observed_availability_pct: float = 99.95,
) -> dict[str, Any]:
    """Generate a concise executive reliability digest for leadership."""
    if not week_label.strip() or not team_name.strip():
        raise ValueError("week_label and team_name must be non-empty.")
    metrics = compute_shift_metrics(pages)
    sla_met = observed_availability_pct >= sla_target_pct
    headline = "SLA Met / 达标" if sla_met else "SLA Breached / 未达标"
    lines = [
        f"# Executive Reliability Digest — {team_name} ({week_label})",
        "",
        f"- **SLA Status**: {headline} ({observed_availability_pct:.3f}% vs target {sla_target_pct:.3f}%)",
        f"- **Paging Load**: {metrics['total_pages']} pages ({metrics['off_hours_pages']} off-hours)",
        f"- **Escalation Rate**: {metrics['escalation_rate_pct']}% | **Noise Ratio**: {metrics['false_positive_pct']}%",
        f"- **Responder Fatigue**: `{metrics['fatigue_risk'].upper()}`",
        "",
        "## Action Focus / 本周重点",
        "",
    ]
    if not sla_met:
        lines.append("- Prioritize postmortem remediation items to recover error budget.")
    if metrics["fatigue_risk"] in ("medium", "high"):
        lines.append("- Schedule alert-tuning sprint to reduce off-hours and false-positive pages.")
    if sla_met and metrics["fatigue_risk"] == "low":
        lines.append("- Maintain current monitoring posture and on-call cadence.")

    return {
        "week_label": week_label,
        "team_name": team_name,
        "sla_met": sla_met,
        "fatigue_risk": metrics["fatigue_risk"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_shift_metrics",
        "description": "Compute weekly paging load, escalation rate, MTTA/p90, noisy services, and fatigue risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pages": {"type": "array", "items": {"type": "object"}},
                "fatigue_page_limit": {"type": "integer", "default": 15},
                "off_hours_limit": {"type": "integer", "default": 6},
            },
            "required": ["pages"],
        },
    },
    {
        "name": "build_carryover_checklist",
        "description": "Build a prioritized handoff checklist from open incidents, active silences, and risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "open_incidents": {"type": "array", "items": {"type": "object"}},
                "active_silences": {"type": "array", "items": {"type": "object"}},
                "risks": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "render_engineer_handoff_md",
        "description": "Render a bilingual Markdown shift handoff packet for the incoming on-call engineer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "week_label": {"type": "string"},
                "outgoing": {"type": "string"},
                "incoming": {"type": "string"},
                "pages": {"type": "array", "items": {"type": "object"}},
                "open_incidents": {"type": "array", "items": {"type": "object"}},
                "active_silences": {"type": "array", "items": {"type": "object"}},
                "risks": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["week_label", "outgoing", "incoming", "pages"],
        },
    },
    {
        "name": "render_executive_digest_md",
        "description": "Generate a concise executive weekly reliability digest highlighting SLA and fatigue.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "week_label": {"type": "string"},
                "team_name": {"type": "string"},
                "pages": {"type": "array", "items": {"type": "object"}},
                "sla_target_pct": {"type": "number", "default": 99.9},
                "observed_availability_pct": {"type": "number", "default": 99.95},
            },
            "required": ["week_label", "team_name", "pages"],
        },
    },
]

TOOL_HANDLERS = {
    "compute_shift_metrics": compute_shift_metrics,
    "build_carryover_checklist": build_carryover_checklist,
    "render_engineer_handoff_md": render_engineer_handoff_md,
    "render_executive_digest_md": render_executive_digest_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Weekly On-Call Summary & Escalation Doc CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
