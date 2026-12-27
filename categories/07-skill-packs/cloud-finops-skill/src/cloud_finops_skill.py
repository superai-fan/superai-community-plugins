"""Pure-stdlib cloud FinOps cost-optimization review and memo toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cloud-finops-skill"

_DEFAULT_REQUIRED_TAGS = ("owner", "service", "cost_center")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_finops_resources",
        "description": "Audit cloud resources for idle assets, rightsizing, egress, and storage tiering waste.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resources": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["resources"],
        },
    },
    {
        "name": "calculate_savings_plan",
        "description": "Calculate projected monthly and annual savings from waste reduction and commitments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_monthly_spend": {"type": "number"},
                "waste_savings": {"type": "number"},
                "commitment_coverage_pct": {"type": "number"},
                "target_coverage_pct": {"type": "number"},
                "commitment_discount_pct": {"type": "number"},
            },
            "required": ["total_monthly_spend"],
        },
    },
    {
        "name": "check_tagging_hygiene",
        "description": "Score cost-allocation tagging coverage across cloud resources.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resources": {"type": "array", "items": {"type": "object"}},
                "required_tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["resources"],
        },
    },
    {
        "name": "build_finops_checklist",
        "description": "Generate a six-lever FinOps review checklist.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "render_finops_memo",
        "description": "Render an executive Markdown FinOps optimization memo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "team": {"type": "string"},
                "period": {"type": "string"},
                "resources": {"type": "array", "items": {"type": "object"}},
                "commitment_coverage_pct": {"type": "number"},
                "target_coverage_pct": {"type": "number"},
            },
            "required": ["team", "resources"],
        },
    },
]


def audit_finops_resources(resources: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit resources for idle waste, rightsizing, egress, and tiering."""
    if not isinstance(resources, list):
        raise ValueError("resources must be a list")
    total_spend = 0.0
    total_savings = 0.0
    findings: list[dict[str, Any]] = []

    for raw in resources:
        if not isinstance(raw, dict):
            continue
        rid = str(raw.get("id", "resource")).strip()
        rtype = str(raw.get("type", "compute")).strip().lower()
        cost = max(0.0, float(raw.get("monthly_cost", 0.0)))
        total_spend += cost
        if raw.get("idle", False):
            est = round(cost * 0.95, 2)
            total_savings += est
            findings.append({"id": rid, "lever": "idle", "severity": "high", "monthly_savings": est, "advice": "Verify zero active consumers and decommission or snapshot-archive."})
            continue
        cpu = raw.get("avg_cpu_pct")
        if rtype == "compute" and cpu is not None and float(cpu) < 20.0:
            est = round(cost * 0.35, 2)
            total_savings += est
            findings.append({"id": rid, "lever": "rightsizing", "severity": "medium", "monthly_savings": est, "advice": f"Average CPU is {cpu}%; step down one instance size."})
        egress = raw.get("egress_pct_of_cost")
        if egress is not None and float(egress) >= 25.0:
            est = round(cost * (float(egress) / 100.0) * 0.30, 2)
            total_savings += est
            findings.append({"id": rid, "lever": "egress", "severity": "medium", "monthly_savings": est, "advice": "Add regional caching or private endpoints to trim egress fees."})
        if rtype == "storage" and str(raw.get("storage_tier", "hot")).lower() == "hot" and int(raw.get("cold_days", 0)) >= 60:
            est = round(cost * 0.45, 2)
            total_savings += est
            findings.append({"id": rid, "lever": "storage_tiering", "severity": "medium", "monthly_savings": est, "advice": "Move data older than 60 days to infrequent/archive tier."})

    findings.sort(key=lambda x: (-x["monthly_savings"], x["id"]))
    pct = round((total_savings / total_spend) * 100.0, 2) if total_spend > 0 else 0.0
    return {
        "resource_count": len(resources),
        "total_monthly_spend": round(total_spend, 2),
        "total_estimated_monthly_savings": round(total_savings, 2),
        "savings_pct": pct,
        "findings": findings,
    }


def check_tagging_hygiene(resources: list[dict[str, Any]], required_tags: list[str] | None = None) -> dict[str, Any]:
    """Score cost-allocation tag completeness across resources."""
    if not isinstance(resources, list):
        raise ValueError("resources must be a list")
    req = [str(t).strip().lower() for t in (required_tags or list(_DEFAULT_REQUIRED_TAGS)) if str(t).strip()]
    untagged_ids: list[str] = []
    fully_tagged = 0
    total_checks = 0
    passed_checks = 0
    for raw in resources:
        if not isinstance(raw, dict):
            continue
        tags = {str(k).strip().lower(): str(v).strip() for k, v in (raw.get("tags") or {}).items()}
        missing = [t for t in req if not tags.get(t)]
        total_checks += len(req)
        passed_checks += len(req) - len(missing)
        if not missing:
            fully_tagged += 1
        else:
            untagged_ids.append(str(raw.get("id", "resource")))

    score = round((passed_checks / total_checks) * 100) if total_checks > 0 else 100
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "required_tags": req,
        "total_resources": len(resources),
        "fully_tagged": fully_tagged,
        "untagged_ids": untagged_ids,
        "hygiene_score": score,
        "grade": grade,
    }


def calculate_savings_plan(
    total_monthly_spend: float,
    waste_savings: float = 0.0,
    commitment_coverage_pct: float = 30.0,
    target_coverage_pct: float = 70.0,
    commitment_discount_pct: float = 28.0,
) -> dict[str, Any]:
    """Calculate projected monthly and annual savings."""
    spend = max(0.0, float(total_monthly_spend))
    waste = max(0.0, min(spend, float(waste_savings)))
    curr_cov = max(0.0, min(100.0, float(commitment_coverage_pct)))
    tgt_cov = max(0.0, min(100.0, float(target_coverage_pct)))
    disc = max(0.0, min(70.0, float(commitment_discount_pct)))

    residual_spend = max(0.0, spend - waste)
    delta_cov = max(0.0, tgt_cov - curr_cov) / 100.0
    commit_savings = round(residual_spend * delta_cov * (disc / 100.0), 2)
    monthly_total = round(waste + commit_savings, 2)
    return {
        "current_monthly_spend": round(spend, 2),
        "waste_monthly_savings": round(waste, 2),
        "commitment_monthly_savings": commit_savings,
        "total_monthly_savings": monthly_total,
        "annual_savings": round(monthly_total * 12.0, 2),
        "projected_monthly_spend": round(spend - monthly_total, 2),
        "target_coverage_pct": tgt_cov,
    }


def build_finops_checklist() -> dict[str, Any]:
    """Generate a structured six-lever FinOps review checklist."""
    items = [
        {"lever": "rightsizing", "item": "Review compute with avg CPU < 20% or memory < 30% over 14 days."},
        {"lever": "idle", "item": "Remove unattached block volumes, stale snapshots, and zero-traffic endpoints."},
        {"lever": "egress", "item": "Audit cross-AZ and public internet egress hotspots."},
        {"lever": "storage_tiering", "item": "Enable lifecycle policies moving cold objects > 60 days to archive tiers."},
        {"lever": "commitments", "item": "Verify savings plan / reserved capacity coverage against steady-state baseline."},
        {"lever": "tagging", "item": "Enforce owner, service, and cost_center tags on all new resources."},
    ]
    return {"count": len(items), "checklist": items}


def render_finops_memo(
    team: str,
    resources: list[dict[str, Any]],
    period: str = "2027-Q1",
    commitment_coverage_pct: float = 35.0,
    target_coverage_pct: float = 70.0,
) -> dict[str, Any]:
    """Render an executive Markdown FinOps review memo."""
    if not team.strip():
        raise ValueError("team must be non-empty")
    audit = audit_finops_resources(resources)
    tagging = check_tagging_hygiene(resources)
    plan = calculate_savings_plan(
        audit["total_monthly_spend"],
        waste_savings=audit["total_estimated_monthly_savings"],
        commitment_coverage_pct=commitment_coverage_pct,
        target_coverage_pct=target_coverage_pct,
    )
    lines = [
        f"# FinOps Cost Review Memo: {team.strip()} ({period})",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Monthly Spend | ${audit['total_monthly_spend']:,.2f} |",
        f"| Waste Savings / mo | ${plan['waste_monthly_savings']:,.2f} |",
        f"| Commitment Savings / mo | ${plan['commitment_monthly_savings']:,.2f} |",
        f"| **Projected Annual Savings** | **${plan['annual_savings']:,.2f}** |",
        f"| Tagging Hygiene | {tagging['hygiene_score']}/100 (Grade {tagging['grade']}) |",
        "",
        "## Top Savings Opportunities",
        "| Resource | Lever | Monthly Savings | Advice |",
        "| --- | --- | --- | --- |",
    ]
    for f in audit["findings"]:
        lines.append(f"| `{f['id']}` | `{f['lever']}` | ${f['monthly_savings']:,.2f} | {f['advice']} |")
    if not audit["findings"]:
        lines.append("| — | — | $0.00 | No immediate waste detected. |")

    return {
        "markdown": "\n".join(lines) + "\n",
        "audit": audit,
        "tagging": tagging,
        "savings_plan": plan,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_finops_resources":
            result = audit_finops_resources(payload["resources"])
        elif name == "calculate_savings_plan":
            result = calculate_savings_plan(
                payload["total_monthly_spend"],
                float(payload.get("waste_savings", 0.0)),
                float(payload.get("commitment_coverage_pct", 30.0)),
                float(payload.get("target_coverage_pct", 70.0)),
                float(payload.get("commitment_discount_pct", 28.0)),
            )
        elif name == "check_tagging_hygiene":
            result = check_tagging_hygiene(payload["resources"], payload.get("required_tags"))
        elif name == "build_finops_checklist":
            result = build_finops_checklist()
        elif name == "render_finops_memo":
            result = render_finops_memo(
                team=payload["team"],
                resources=payload["resources"],
                period=str(payload.get("period", "2027-Q1")),
                commitment_coverage_pct=float(payload.get("commitment_coverage_pct", 35.0)),
                target_coverage_pct=float(payload.get("target_coverage_pct", 70.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Cloud FinOps cost-optimization review skill")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
