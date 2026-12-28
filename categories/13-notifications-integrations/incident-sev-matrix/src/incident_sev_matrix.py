"""Impact-Urgency Severity Matrix Classifier (superai-incident-sev-matrix).

Pure Python 3.12 standard-library module mapping impact x urgency axes and
safety overrides (data loss, security, revenue, no workaround) to SEV1-SEV4,
SLA response targets, escalation trees, and Markdown matrix docs.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-incident-sev-matrix"
LEVELS = ("critical", "high", "medium", "low")

SEV_MATRIX: dict[tuple[str, str], str] = {
    ("critical", "critical"): "SEV1",
    ("critical", "high"): "SEV1",
    ("critical", "medium"): "SEV2",
    ("critical", "low"): "SEV2",
    ("high", "critical"): "SEV1",
    ("high", "high"): "SEV2",
    ("high", "medium"): "SEV2",
    ("high", "low"): "SEV3",
    ("medium", "critical"): "SEV2",
    ("medium", "high"): "SEV2",
    ("medium", "medium"): "SEV3",
    ("medium", "low"): "SEV4",
    ("low", "critical"): "SEV3",
    ("low", "high"): "SEV3",
    ("low", "medium"): "SEV4",
    ("low", "low"): "SEV4",
}

SEV_TARGETS: dict[str, dict[str, Any]] = {
    "SEV1": {"label": "Critical", "ack_minutes": 5, "update_minutes": 15, "resolve_minutes": 60, "page_immediate": True},
    "SEV2": {"label": "Major", "ack_minutes": 15, "update_minutes": 30, "resolve_minutes": 240, "page_immediate": True},
    "SEV3": {"label": "Minor", "ack_minutes": 60, "update_minutes": 120, "resolve_minutes": 1440, "page_immediate": False},
    "SEV4": {"label": "Low", "ack_minutes": 240, "update_minutes": 480, "resolve_minutes": 4320, "page_immediate": False},
}

ESCALATION_STEPS: dict[str, list[dict[str, Any]]] = {
    "SEV1": [
        {"tier": 1, "role": "primary-oncall", "timeout_minutes": 5},
        {"tier": 2, "role": "incident-commander", "timeout_minutes": 10},
        {"tier": 3, "role": "engineering-director", "timeout_minutes": 15},
        {"tier": 4, "role": "vp-engineering", "timeout_minutes": 30},
    ],
    "SEV2": [
        {"tier": 1, "role": "primary-oncall", "timeout_minutes": 15},
        {"tier": 2, "role": "secondary-oncall", "timeout_minutes": 15},
        {"tier": 3, "role": "incident-commander", "timeout_minutes": 30},
    ],
    "SEV3": [
        {"tier": 1, "role": "service-owner", "timeout_minutes": 60},
        {"tier": 2, "role": "team-lead", "timeout_minutes": 120},
    ],
    "SEV4": [
        {"tier": 1, "role": "service-queue", "timeout_minutes": 240},
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_impact_urgency",
        "description": "Classify an incident into SEV1-SEV4 using an impact-by-urgency matrix with safety overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Incident"},
                "impact": {"type": "string", "enum": list(LEVELS)},
                "urgency": {"type": "string", "enum": list(LEVELS)},
                "revenue_impact": {"type": "boolean", "default": False},
                "data_loss_risk": {"type": "boolean", "default": False},
                "security_incident": {"type": "boolean", "default": False},
                "workaround_available": {"type": "boolean", "default": True},
            },
            "required": ["impact", "urgency"],
        },
    },
    {
        "name": "build_escalation_tree",
        "description": "Return ordered escalation tiers, timeout hops, and response SLA targets for a severity level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "severity": {"type": "string", "enum": list(SEV_TARGETS.keys())},
                "team_name": {"type": "string", "default": "core-platform"},
            },
            "required": ["severity"],
        },
    },
    {
        "name": "batch_classify_incidents",
        "description": "Classify multiple incidents and summarize severity distribution and immediate-page count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incidents": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["incidents"],
        },
    },
    {
        "name": "render_matrix_markdown",
        "description": "Render the complete bilingual impact-by-urgency severity matrix and SLA table in Markdown.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _upgrade_one(sev: str) -> str:
    order = ("SEV1", "SEV2", "SEV3", "SEV4")
    idx = order.index(sev)
    return order[max(0, idx - 1)]


def classify_impact_urgency(
    impact: str,
    urgency: str,
    title: str = "Incident",
    revenue_impact: bool = False,
    data_loss_risk: bool = False,
    security_incident: bool = False,
    workaround_available: bool = True,
) -> dict[str, Any]:
    """Classify an incident into SEV1-SEV4 with overrides and SLA targets."""
    imp = str(impact or "").strip().lower()
    urg = str(urgency or "").strip().lower()
    if imp not in LEVELS:
        raise ValueError(f"Unsupported impact level: {impact!r}; expected {LEVELS}")
    if urg not in LEVELS:
        raise ValueError(f"Unsupported urgency level: {urgency!r}; expected {LEVELS}")

    base_sev = SEV_MATRIX[(imp, urg)]
    sev = base_sev
    adjustments: list[str] = [f"matrix({imp},{urg})->{base_sev}"]

    if revenue_impact:
        upgraded = _upgrade_one(sev)
        if upgraded != sev:
            adjustments.append(f"revenue_impact:{sev}->{upgraded}")
            sev = upgraded
    if not workaround_available and sev in {"SEV3", "SEV4"}:
        upgraded = _upgrade_one(sev)
        adjustments.append(f"no_workaround:{sev}->{upgraded}")
        sev = upgraded
    if data_loss_risk and sev != "SEV1":
        adjustments.append(f"data_loss_risk:{sev}->SEV1")
        sev = "SEV1"
    if security_incident and sev != "SEV1":
        adjustments.append(f"security_incident:{sev}->SEV1")
        sev = "SEV1"

    targets = dict(SEV_TARGETS[sev])
    return {
        "title": str(title).strip() or "Incident",
        "impact": imp,
        "urgency": urg,
        "base_severity": base_sev,
        "severity": sev,
        "upgraded": sev != base_sev,
        "adjustments": adjustments,
        "sla_targets": targets,
    }


def build_escalation_tree(
    severity: str,
    team_name: str = "core-platform",
) -> dict[str, Any]:
    """Build ordered escalation tiers and SLA targets for a severity."""
    sev = str(severity or "").strip().upper()
    if sev not in SEV_TARGETS:
        raise ValueError(f"Unsupported severity: {severity!r}")
    team = str(team_name or "core-platform").strip()
    steps = [
        {**step, "target": f"{team}:{step['role']}"}
        for step in ESCALATION_STEPS[sev]
    ]
    return {
        "severity": sev,
        "team_name": team,
        "tier_count": len(steps),
        "total_escalation_minutes": sum(s["timeout_minutes"] for s in steps),
        "sla_targets": dict(SEV_TARGETS[sev]),
        "steps": steps,
    }


def batch_classify_incidents(incidents: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify a batch of incidents and report distribution metrics."""
    if not isinstance(incidents, list):
        raise ValueError("incidents must be a list")

    counts = {"SEV1": 0, "SEV2": 0, "SEV3": 0, "SEV4": 0}
    results: list[dict[str, Any]] = []
    page_now = 0

    for idx, raw in enumerate(incidents):
        if not isinstance(raw, dict):
            raise ValueError(f"incidents[{idx}] must be an object")
        res = classify_impact_urgency(
            title=str(raw.get("title", f"Incident-{idx + 1}")),
            impact=str(raw.get("impact", "medium")),
            urgency=str(raw.get("urgency", "medium")),
            revenue_impact=bool(raw.get("revenue_impact", False)),
            data_loss_risk=bool(raw.get("data_loss_risk", False)),
            security_incident=bool(raw.get("security_incident", False)),
            workaround_available=bool(raw.get("workaround_available", True)),
        )
        counts[res["severity"]] += 1
        if res["sla_targets"]["page_immediate"]:
            page_now += 1
        results.append(res)

    return {
        "total_incidents": len(results),
        "immediate_page_count": page_now,
        "severity_counts": counts,
        "results": results,
    }


def render_matrix_markdown() -> dict[str, Any]:
    """Render the bilingual impact-by-urgency severity matrix in Markdown."""
    lines = [
        "# Incident Severity Matrix / 故障影响面与紧急度定级矩阵",
        "",
        "| Impact \\\\ Urgency | Critical | High | Medium | Low |",
        "| --- | --- | --- | --- | --- |",
    ]
    for imp in LEVELS:
        row = " | ".join(SEV_MATRIX[(imp, urg)] for urg in LEVELS)
        lines.append(f"| **{imp.title()}** | {row} |")

    lines.extend(["", "## SLA Response Targets", "| Severity | Ack (m) | Update (m) | Resolve (m) | Page |", "| --- | --- | --- | --- | --- |"])
    for sev, tgt in SEV_TARGETS.items():
        lines.append(f"| {sev} ({tgt['label']}) | {tgt['ack_minutes']} | {tgt['update_minutes']} | {tgt['resolve_minutes']} | {'YES' if tgt['page_immediate'] else 'NO'} |")

    return {"matrix_size": "4x4", "markdown": "\n".join(lines)}


TOOL_HANDLERS = {
    "classify_impact_urgency": classify_impact_urgency,
    "build_escalation_tree": build_escalation_tree,
    "batch_classify_incidents": batch_classify_incidents,
    "render_matrix_markdown": render_matrix_markdown,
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
    parser = argparse.ArgumentParser(description="Impact-Urgency Severity Matrix Classifier CLI")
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
