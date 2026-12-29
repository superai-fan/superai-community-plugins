"""Pure-stdlib technical debt register, WSJF/ICE scorer, and sprint planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-tech-debt-skill"

_VALID_METHODS = ("wsjf", "ice", "interest")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_debt_items",
        "description": "Score and rank technical debt items via WSJF, ICE, or interest-rate formulas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "method": {"type": "string", "enum": list(_VALID_METHODS)},
            },
            "required": ["items"],
        },
    },
    {
        "name": "group_by_module",
        "description": "Group debt items by module to expose effort and interest hotspots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
    {
        "name": "plan_sprint_paydown",
        "description": "Allocate highest-priority debt items into a sprint capacity budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "capacity_days": {"type": "number"},
                "method": {"type": "string", "enum": list(_VALID_METHODS)},
            },
            "required": ["items", "capacity_days"],
        },
    },
    {
        "name": "audit_debt_register",
        "description": "Audit debt register entries for missing owners, modules, effort, and criteria.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_quarterly_report",
        "description": "Render a clean Markdown quarterly technical debt report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "quarter": {"type": "string"},
                "items": {"type": "array", "items": {"type": "object"}},
                "capacity_days": {"type": "number"},
                "method": {"type": "string", "enum": list(_VALID_METHODS)},
            },
            "required": ["items"],
        },
    },
]


def _compute_score(item: dict[str, Any], method: str) -> float:
    effort = max(0.5, float(item.get("effort_days", 1.0)))
    if method == "wsjf":
        bv = float(item.get("business_value", 5.0))
        tc = float(item.get("time_criticality", 5.0))
        rr = float(item.get("risk_reduction", 5.0))
        return round((bv + tc + rr) / effort, 2)
    if method == "ice":
        imp = float(item.get("impact", 5.0))
        conf = float(item.get("confidence", 5.0))
        ease = float(item.get("ease", 5.0))
        return round(imp * conf * ease, 2)
    monthly_hours = float(item.get("monthly_interest_hours", 4.0))
    return round(monthly_hours / (effort * 8.0), 3)


def score_debt_items(items: list[dict[str, Any]], method: str = "wsjf") -> dict[str, Any]:
    """Score and rank technical debt items."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    m = method.strip().lower()
    if m not in _VALID_METHODS:
        raise ValueError(f"method must be one of {_VALID_METHODS}")
    ranked: list[dict[str, Any]] = []
    for idx, raw in enumerate(items, start=1):
        if not isinstance(raw, dict):
            continue
        score = _compute_score(raw, m)
        ranked.append({
            "id": str(raw.get("id", f"TD-{idx}")),
            "title": str(raw.get("title", "Untitled debt")),
            "module": str(raw.get("module", "unassigned")),
            "risk": str(raw.get("risk", "medium")).lower(),
            "effort_days": max(0.5, float(raw.get("effort_days", 1.0))),
            "monthly_interest_hours": float(raw.get("monthly_interest_hours", 0.0)),
            "owner": str(raw.get("owner", "")),
            "score": score,
        })
    ranked.sort(key=lambda x: (-x["score"], x["effort_days"], x["id"]))
    return {"method": m, "count": len(ranked), "ranked": ranked}


def group_by_module(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate debt items by module to identify hotspots."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    groups: dict[str, dict[str, Any]] = {}
    for raw in items:
        if not isinstance(raw, dict):
            continue
        mod = str(raw.get("module", "unassigned")).strip() or "unassigned"
        g = groups.setdefault(mod, {"module": mod, "count": 0, "total_effort_days": 0.0, "total_monthly_interest_hours": 0.0, "high_risk_count": 0})
        g["count"] += 1
        g["total_effort_days"] = round(g["total_effort_days"] + float(raw.get("effort_days", 1.0)), 2)
        g["total_monthly_interest_hours"] = round(g["total_monthly_interest_hours"] + float(raw.get("monthly_interest_hours", 0.0)), 2)
        if str(raw.get("risk", "")).lower() in ("high", "critical"):
            g["high_risk_count"] += 1
    hotspots = sorted(groups.values(), key=lambda x: (-x["total_monthly_interest_hours"], -x["high_risk_count"], -x["total_effort_days"]))
    return {"module_count": len(hotspots), "hotspots": hotspots}


def plan_sprint_paydown(items: list[dict[str, Any]], capacity_days: float, method: str = "wsjf") -> dict[str, Any]:
    """Allocate highest-scoring debt items into a sprint capacity budget."""
    budget = float(capacity_days)
    if budget <= 0:
        raise ValueError("capacity_days must be > 0")
    scored = score_debt_items(items, method=method)["ranked"]
    selected: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    used = 0.0
    retired_hours = 0.0
    for item in scored:
        if used + item["effort_days"] <= budget:
            selected.append(item)
            used = round(used + item["effort_days"], 2)
            retired_hours = round(retired_hours + item["monthly_interest_hours"], 2)
        else:
            deferred.append(item)
    util = round((used / budget) * 100.0, 1)
    return {
        "method": method,
        "capacity_days": budget,
        "used_days": used,
        "utilization_pct": util,
        "retired_monthly_interest_hours": retired_hours,
        "selected_ids": [i["id"] for i in selected],
        "selected": selected,
        "deferred": deferred,
    }


def audit_debt_register(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate technical debt register completeness and ownership hygiene."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    issues: list[dict[str, str]] = []
    for idx, raw in enumerate(items, start=1):
        if not isinstance(raw, dict):
            issues.append({"id": f"#{idx}", "rule": "invalid_entry"})
            continue
        did = str(raw.get("id", f"TD-{idx}"))
        if not str(raw.get("owner", "")).strip():
            issues.append({"id": did, "rule": "missing_owner"})
        if not str(raw.get("module", "")).strip():
            issues.append({"id": did, "rule": "missing_module"})
        if raw.get("effort_days") is None or float(raw.get("effort_days", 0)) <= 0:
            issues.append({"id": did, "rule": "missing_effort_estimate"})
        if not str(raw.get("acceptance_criteria", "")).strip():
            issues.append({"id": did, "rule": "missing_acceptance_criteria"})
    denom = max(1, len(items) * 4)
    score = max(0, round(((denom - len(issues)) / denom) * 100))
    return {
        "total_items": len(items),
        "hygiene_score": score,
        "clean": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }


def render_quarterly_report(
    items: list[dict[str, Any]],
    quarter: str = "2027-Q1",
    capacity_days: float = 10.0,
    method: str = "wsjf",
) -> dict[str, Any]:
    """Render a clean Markdown quarterly technical debt report."""
    scored = score_debt_items(items, method=method)
    modules = group_by_module(items)
    plan = plan_sprint_paydown(items, capacity_days=capacity_days, method=method)
    audit = audit_debt_register(items)

    lines = [
        f"# Quarterly Technical Debt Report: {quarter}",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total Items | {scored['count']} |",
        f"| Scoring Method | `{method.upper()}` |",
        f"| Register Hygiene | {audit['hygiene_score']}/100 |",
        f"| Planned Capacity | {plan['used_days']}/{plan['capacity_days']} days ({plan['utilization_pct']}%) |",
        f"| Interest Retired | {plan['retired_monthly_interest_hours']} hrs/month |",
        "",
        "## Priority Queue",
        "| Rank | ID | Module | Effort (d) | Score | Title |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for rank, item in enumerate(scored["ranked"], start=1):
        lines.append(f"| {rank} | `{item['id']}` | `{item['module']}` | {item['effort_days']} | {item['score']} | {item['title']} |")

    lines.extend(["", "## Module Hotspots", "| Module | Items | Effort (d) | Monthly Interest (h) |", "| --- | --- | --- | --- |"])
    for h in modules["hotspots"]:
        lines.append(f"| `{h['module']}` | {h['count']} | {h['total_effort_days']} | {h['total_monthly_interest_hours']} |")

    return {
        "markdown": "\n".join(lines) + "\n",
        "scored": scored,
        "modules": modules,
        "plan": plan,
        "audit": audit,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "score_debt_items":
            result = score_debt_items(payload["items"], str(payload.get("method", "wsjf")))
        elif name == "group_by_module":
            result = group_by_module(payload["items"])
        elif name == "plan_sprint_paydown":
            result = plan_sprint_paydown(payload["items"], float(payload["capacity_days"]), str(payload.get("method", "wsjf")))
        elif name == "audit_debt_register":
            result = audit_debt_register(payload["items"])
        elif name == "render_quarterly_report":
            result = render_quarterly_report(
                items=payload["items"],
                quarter=str(payload.get("quarter", "2027-Q1")),
                capacity_days=float(payload.get("capacity_days", 10.0)),
                method=str(payload.get("method", "wsjf")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Technical debt register and prioritization skill")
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
