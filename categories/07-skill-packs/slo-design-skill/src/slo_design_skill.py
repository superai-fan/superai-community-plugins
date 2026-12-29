"""Pure-stdlib SRE SLI/SLO, error-budget, and multi-burn-rate alert toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-slo-design-skill"

_VALID_SLI_TYPES = ("availability", "latency", "freshness", "correctness")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_slo_spec",
        "description": "Validate user-journey SLI, target percentage, rolling window, and exhaustion playbook.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slo": {"type": "object"},
            },
            "required": ["slo"],
        },
    },
    {
        "name": "compute_error_budget",
        "description": "Compute allowed error budget %, budget minutes, remaining %, and burn rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_pct": {"type": "number"},
                "window_days": {"type": "integer"},
                "observed_error_pct": {"type": "number"},
            },
            "required": ["target_pct"],
        },
    },
    {
        "name": "build_burn_rate_alerts",
        "description": "Generate multi-window multi-burn-rate alert rules for an SLO target.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_pct": {"type": "number"},
                "window_days": {"type": "integer"},
            },
            "required": ["target_pct"],
        },
    },
    {
        "name": "score_slo_quality",
        "description": "Score SLO specification quality (0-100, Grade A-D) with improvements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slo": {"type": "object"},
            },
            "required": ["slo"],
        },
    },
    {
        "name": "render_slo_spec",
        "description": "Render a clean Markdown SLI/SLO specification with budgets and burn-rate alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slo": {"type": "object"},
                "observed_error_pct": {"type": "number"},
            },
            "required": ["slo"],
        },
    },
]


def compute_error_budget(
    target_pct: float,
    window_days: int = 30,
    observed_error_pct: float | None = None,
) -> dict[str, Any]:
    """Compute error budget percentage, minutes, remaining budget, and burn rate."""
    tgt = float(target_pct)
    if tgt <= 0.0 or tgt >= 100.0:
        raise ValueError("target_pct must be strictly between 0 and 100")
    days = int(window_days)
    if days < 1 or days > 365:
        raise ValueError("window_days must be between 1 and 365")

    budget_pct = round(100.0 - tgt, 6)
    total_minutes = days * 24 * 60
    budget_minutes = round(total_minutes * (budget_pct / 100.0), 2)

    remaining_pct = None
    burn_rate = None
    exhausted = False
    if observed_error_pct is not None:
        obs = max(0.0, float(observed_error_pct))
        burn_rate = round(obs / budget_pct, 2)
        remaining_pct = round(max(0.0, (1.0 - obs / budget_pct) * 100.0), 2)
        exhausted = obs >= budget_pct

    return {
        "target_pct": tgt,
        "window_days": days,
        "error_budget_pct": budget_pct,
        "budget_minutes": budget_minutes,
        "observed_error_pct": observed_error_pct,
        "remaining_budget_pct": remaining_pct,
        "burn_rate": burn_rate,
        "exhausted": exhausted,
    }


def build_burn_rate_alerts(target_pct: float, window_days: int = 30) -> dict[str, Any]:
    """Generate multi-window multi-burn-rate alert thresholds (SRE workbook style)."""
    budget = compute_error_budget(target_pct, window_days=window_days)
    err_budget = budget["error_budget_pct"]
    templates = (
        ("fast_burn_page", "page", 14.4, "1h", "5m", 2.0),
        ("medium_burn_page", "page", 6.0, "6h", "30m", 5.0),
        ("slow_burn_ticket_1d", "ticket", 3.0, "1d", "2h", 10.0),
        ("slow_burn_ticket_3d", "ticket", 1.0, "3d", "6h", 10.0),
    )
    rules: list[dict[str, Any]] = []
    for name, action, mult, long_w, short_w, consumed_pct in templates:
        rules.append({
            "name": name,
            "action": action,
            "burn_rate": mult,
            "long_window": long_w,
            "short_window": short_w,
            "budget_consumed_pct": consumed_pct,
            "error_pct_threshold": round(err_budget * mult, 5),
        })
    return {
        "target_pct": budget["target_pct"],
        "window_days": budget["window_days"],
        "error_budget_pct": err_budget,
        "rules": rules,
    }


def validate_slo_spec(slo: dict[str, Any]) -> dict[str, Any]:
    """Validate an SLO specification payload."""
    if not isinstance(slo, dict):
        raise ValueError("slo must be an object")
    issues: list[dict[str, str]] = []
    for req in ("service", "user_journey", "owner"):
        if not str(slo.get(req, "")).strip():
            issues.append({"rule": f"missing_{req}", "severity": "error", "detail": f"Field '{req}' is required."})

    sli_type = str(slo.get("sli_type", "")).strip().lower()
    if sli_type not in _VALID_SLI_TYPES:
        issues.append({"rule": "invalid_sli_type", "severity": "error", "detail": f"sli_type must be one of {_VALID_SLI_TYPES}."})

    if not str(slo.get("good_events_def", "")).strip() or not str(slo.get("total_events_def", "")).strip():
        issues.append({"rule": "missing_sli_ratio_definition", "severity": "error", "detail": "Define both good_events_def and total_events_def."})

    target = slo.get("target_pct")
    if target is None:
        issues.append({"rule": "missing_target_pct", "severity": "error", "detail": "Specify target_pct."})
    else:
        tgt_val = float(target)
        if tgt_val >= 100.0:
            issues.append({"rule": "unrealistic_100_pct_target", "severity": "error", "detail": "Avoid 100% targets; reserve an error budget for safe change."})
        elif tgt_val < 90.0:
            issues.append({"rule": "low_target_review", "severity": "warning", "detail": f"Target {tgt_val}% is unusually low; confirm user expectation."})

    window = int(slo.get("window_days", 0))
    if window < 7 or window > 90:
        issues.append({"rule": "nonstandard_window_days", "severity": "warning", "detail": "Prefer rolling windows between 7 and 90 days (e.g., 28 or 30)."})

    if not str(slo.get("exhaustion_playbook", "")).strip():
        issues.append({"rule": "missing_exhaustion_playbook", "severity": "warning", "detail": "Document what actions trigger when error budget hits 0%."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "error_count": errors,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "issues": issues,
    }


def score_slo_quality(slo: dict[str, Any]) -> dict[str, Any]:
    """Score SLO design quality (0-100, Grade A-D)."""
    val = validate_slo_spec(slo)
    score = max(0, 100 - val["error_count"] * 18 - val["warning_count"] * 8)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    recs = [i["detail"] for i in val["issues"]]
    return {
        "score": score,
        "grade": grade,
        "valid": val["valid"],
        "recommendations": recs,
        "validation": val,
    }


def render_slo_spec(slo: dict[str, Any], observed_error_pct: float | None = None) -> dict[str, Any]:
    """Render a clean Markdown SLI/SLO specification."""
    qual = score_slo_quality(slo)
    tgt = float(slo.get("target_pct", 99.9))
    window = int(slo.get("window_days", 30))
    budget = compute_error_budget(tgt, window_days=window, observed_error_pct=observed_error_pct) if 0 < tgt < 100 else None
    alerts = build_burn_rate_alerts(tgt, window_days=window) if 0 < tgt < 100 else None

    lines: list[str] = [
        f"# SLI/SLO Specification: {slo.get('service', 'unknown-service')}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| User Journey | {slo.get('user_journey', 'TBD')} |",
        f"| SLI Type | `{slo.get('sli_type', 'availability')}` |",
        f"| Target / Window | **{tgt}%** over `{window}d` |",
        f"| Owner | {slo.get('owner', 'TBD')} |",
        f"| Spec Quality | **{qual['score']}/100 (Grade {qual['grade']})** |",
        "",
        "## SLI Definition",
        f"- **Good events:** {slo.get('good_events_def', 'TBD')}",
        f"- **Total events:** {slo.get('total_events_def', 'TBD')}",
    ]
    if budget:
        lines.extend([
            "",
            "## Error Budget",
            f"- **Allowed error ratio:** `{budget['error_budget_pct']}%`",
            f"- **Allowed budget minutes:** `{budget['budget_minutes']}` min / {window}d",
        ])
        if budget["remaining_budget_pct"] is not None:
            lines.append(f"- **Remaining budget:** `{budget['remaining_budget_pct']}%` (burn rate `{budget['burn_rate']}x`)")

    if alerts:
        lines.extend([
            "",
            "## Multi-Window Burn-Rate Alerts",
            "| Rule | Action | Burn Rate | Windows (Long/Short) | Error % Threshold |",
            "| --- | --- | --- | --- | --- |",
        ])
        for r in alerts["rules"]:
            lines.append(f"| `{r['name']}` | `{r['action']}` | `{r['burn_rate']}x` | `{r['long_window']}` / `{r['short_window']}` | `{r['error_pct_threshold']}%` |")

    lines.extend([
        "",
        "## Error-Budget Exhaustion Playbook",
        str(slo.get("exhaustion_playbook", "TBD: define feature-freeze or reliability sprint triggers.")),
        "",
    ])
    return {
        "markdown": "\n".join(lines),
        "quality": qual,
        "budget": budget,
        "alerts": alerts,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "validate_slo_spec":
            result = validate_slo_spec(payload["slo"])
        elif name == "compute_error_budget":
            result = compute_error_budget(
                target_pct=payload["target_pct"],
                window_days=int(payload.get("window_days", 30)),
                observed_error_pct=payload.get("observed_error_pct"),
            )
        elif name == "build_burn_rate_alerts":
            result = build_burn_rate_alerts(payload["target_pct"], int(payload.get("window_days", 30)))
        elif name == "score_slo_quality":
            result = score_slo_quality(payload["slo"])
        elif name == "render_slo_spec":
            result = render_slo_spec(payload["slo"], payload.get("observed_error_pct"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SRE SLI/SLO and error-budget design skill")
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
