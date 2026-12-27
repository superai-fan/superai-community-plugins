"""Pure-stdlib resilience and chaos game-day planning and scoring toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-chaos-drill-skill"

_VALID_ENVS = ("staging", "canary", "prod_limited")

_SCENARIOS: dict[str, dict[str, Any]] = {
    "latency_injection": {
        "name": "Downstream Latency Injection",
        "description": "Add controlled latency to a non-critical dependency call to verify timeouts and fallbacks.",
        "default_hypothesis": "p95 latency increases < 20% and error rate remains < 0.5% due to circuit breakers.",
        "default_abort": "Error rate exceeds 2% or p99 latency exceeds 3x baseline for 60s.",
        "signals": ["p95_latency_ms", "p99_latency_ms", "error_rate_pct", "circuit_breaker_open"],
    },
    "dependency_blackhole": {
        "name": "Dependency Unreachable",
        "description": "Drop traffic to a single optional dependency to verify graceful degradation.",
        "default_hypothesis": "Core user flows succeed with cached/fallback responses and zero cascading failures.",
        "default_abort": "Primary checkout/core endpoint error rate exceeds 1%.",
        "signals": ["fallback_hit_rate", "error_rate_pct", "retry_amplification"],
    },
    "instance_termination": {
        "name": "Single Instance Termination",
        "description": "Terminate one healthy service replica to verify autoscaling, health probes, and draining.",
        "default_hypothesis": "Traffic shifts away within 15s with zero dropped customer calls.",
        "default_abort": "Healthy replica ratio drops below 75% or 5xx rate exceeds 1%.",
        "signals": ["healthy_replicas", "5xx_rate", "drain_time_sec"],
    },
    "dns_delay": {
        "name": "DNS Resolution Delay",
        "description": "Introduce transient lookup delays to test resolver caching and timeout bounds.",
        "default_hypothesis": "DNS cache masks transient stalls without exhausting worker pools.",
        "default_abort": "Worker pool saturation exceeds 85% or lookup failures exceed 2%.",
        "signals": ["dns_lookup_ms", "pool_saturation_pct", "timeout_count"],
    },
    "cpu_saturation": {
        "name": "Bounded CPU Contention",
        "description": "Apply temporary CPU pressure on one target replica to inspect throttling and alerts.",
        "default_hypothesis": "Autoscaler responds and alert fires within 5 minutes while SLO holds.",
        "default_abort": "SLO burn rate exceeds 5x or readiness probes fail across > 1 replica.",
        "signals": ["cpu_utilization_pct", "throttle_ratio", "alert_lead_time_sec"],
    },
    "queue_backlog": {
        "name": "Worker Queue Delay",
        "description": "Pause a subset of consumers briefly to verify backpressure and lag alerting.",
        "default_hypothesis": "Queue lag alert fires within 5 min and backlog drains cleanly upon resume.",
        "default_abort": "Queue depth exceeds 5x normal peak or DLQ messages spike unexpectedly.",
        "signals": ["queue_depth", "consumer_lag_sec", "dlq_count"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_fault_scenarios",
        "description": "List curated chaos fault scenarios with safe environment defaults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "environment": {"type": "string", "enum": list(_VALID_ENVS)},
            },
        },
    },
    {
        "name": "create_gameday_plan",
        "description": "Build a structured chaos game-day plan and evaluate its safety gates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "scenario": {"type": "string", "enum": list(_SCENARIOS.keys())},
                "environment": {"type": "string", "enum": list(_VALID_ENVS)},
                "target_service": {"type": "string"},
                "blast_radius_pct": {"type": "number"},
                "duration_minutes": {"type": "integer"},
                "hypothesis": {"type": "string"},
                "abort_trigger": {"type": "string"},
                "kill_switch": {"type": "string"},
                "lead": {"type": "string"},
                "observer": {"type": "string"},
                "peak_traffic": {"type": "boolean"},
                "staging_verified": {"type": "boolean"},
            },
            "required": ["title", "scenario", "target_service"],
        },
    },
    {
        "name": "validate_safety_gates",
        "description": "Validate mandatory chaos drill safety gates before execution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "object"},
            },
            "required": ["plan"],
        },
    },
    {
        "name": "score_drill_result",
        "description": "Score completed chaos drill resilience from detection/recovery metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steady_state_held": {"type": "boolean"},
                "detect_minutes": {"type": "number"},
                "recover_minutes": {"type": "number"},
                "abort_worked": {"type": "boolean"},
                "surprises_found": {"type": "integer"},
            },
            "required": ["steady_state_held"],
        },
    },
    {
        "name": "render_gameday_sheet",
        "description": "Render a clean Markdown chaos game-day execution and scorecard sheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "object"},
                "result": {"type": "object"},
            },
            "required": ["plan"],
        },
    },
]


def list_fault_scenarios(environment: str = "staging") -> dict[str, Any]:
    """List curated chaos scenarios with safe blast-radius caps for an environment."""
    env = environment.strip().lower()
    if env not in _VALID_ENVS:
        raise ValueError(f"environment must be one of {_VALID_ENVS}")
    max_pct = 25.0 if env == "staging" else (10.0 if env == "canary" else 5.0)
    scenarios = []
    for key, spec in _SCENARIOS.items():
        scenarios.append({"id": key, "max_blast_radius_pct": max_pct, **spec})
    return {"environment": env, "max_blast_radius_pct": max_pct, "count": len(scenarios), "scenarios": scenarios}


def validate_safety_gates(plan: dict[str, Any]) -> dict[str, Any]:
    """Validate mandatory safety controls for a chaos game-day plan."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    env = str(plan.get("environment", "staging")).strip().lower()
    max_pct = 25.0 if env == "staging" else (10.0 if env == "canary" else 5.0)
    blast = float(plan.get("blast_radius_pct", 0))
    duration = int(plan.get("duration_minutes", 0))
    blockers: list[str] = []
    warnings: list[str] = []

    if env not in _VALID_ENVS:
        blockers.append(f"invalid_environment:{env}")
    if not str(plan.get("hypothesis", "")).strip():
        blockers.append("missing_steady_state_hypothesis")
    if not str(plan.get("abort_trigger", "")).strip():
        blockers.append("missing_abort_trigger")
    if not str(plan.get("kill_switch", "")).strip():
        blockers.append("missing_kill_switch")
    if blast <= 0 or blast > max_pct:
        blockers.append(f"blast_radius_out_of_bounds:{blast}>max_{max_pct}")
    if duration <= 0 or duration > 60:
        warnings.append(f"duration_review_recommended:{duration}m")
    if plan.get("peak_traffic", False):
        blockers.append("scheduled_during_peak_traffic")
    if env in ("canary", "prod_limited") and not plan.get("staging_verified", False):
        blockers.append("not_verified_in_staging")
    if not str(plan.get("lead", "")).strip():
        blockers.append("missing_gameday_lead")
    if not str(plan.get("observer", "")).strip():
        warnings.append("missing_observer_role")

    return {
        "approved": len(blockers) == 0,
        "environment": env,
        "max_allowed_blast_radius_pct": max_pct,
        "blockers": blockers,
        "warnings": warnings,
    }


def create_gameday_plan(
    title: str,
    scenario: str,
    target_service: str,
    environment: str = "staging",
    blast_radius_pct: float = 5.0,
    duration_minutes: int = 15,
    hypothesis: str = "",
    abort_trigger: str = "",
    kill_switch: str = "Toggle chaos experiment flag OFF and restore baseline config.",
    lead: str = "@sre-lead",
    observer: str = "@oncall-observer",
    peak_traffic: bool = False,
    staging_verified: bool = True,
) -> dict[str, Any]:
    """Create a chaos game-day plan and run safety gate checks."""
    if not title.strip() or not target_service.strip():
        raise ValueError("title and target_service must be non-empty")
    sc_key = scenario.strip().lower()
    if sc_key not in _SCENARIOS:
        raise ValueError(f"scenario must be one of {list(_SCENARIOS.keys())}")
    sc = _SCENARIOS[sc_key]
    plan = {
        "title": title.strip(),
        "scenario": sc_key,
        "scenario_name": sc["name"],
        "target_service": target_service.strip(),
        "environment": environment.strip().lower(),
        "blast_radius_pct": float(blast_radius_pct),
        "duration_minutes": int(duration_minutes),
        "hypothesis": hypothesis.strip() or sc["default_hypothesis"],
        "abort_trigger": abort_trigger.strip() or sc["default_abort"],
        "kill_switch": kill_switch.strip(),
        "signals": list(sc["signals"]),
        "lead": lead.strip(),
        "observer": observer.strip(),
        "peak_traffic": bool(peak_traffic),
        "staging_verified": bool(staging_verified),
    }
    safety = validate_safety_gates(plan)
    return {"plan": plan, "safety": safety}


def score_drill_result(
    steady_state_held: bool,
    detect_minutes: float = 3.0,
    recover_minutes: float = 5.0,
    abort_worked: bool = True,
    surprises_found: int = 0,
) -> dict[str, Any]:
    """Score resilience outcome of a completed chaos drill."""
    score = 0
    notes: list[str] = []
    if steady_state_held:
        score += 40
    else:
        notes.append("Steady-state hypothesis failed; prioritize resilience fix.")
    if detect_minutes <= 3:
        score += 20
    elif detect_minutes <= 10:
        score += 12
    else:
        notes.append("Alert detection exceeded 10 minutes; tighten SLI alerting.")
    if recover_minutes <= 5:
        score += 20
    elif recover_minutes <= 15:
        score += 10
    else:
        notes.append("Recovery exceeded 15 minutes; automate containment/failback.")
    if abort_worked:
        score += 20
    else:
        notes.append("Abort/kill-switch did not respond cleanly; fix stop path immediately.")

    penalty = min(15, max(0, int(surprises_found)) * 5)
    score = max(0, score - penalty)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    verdict = "resilient" if score >= 80 and steady_state_held and abort_worked else (
        "partial_gap" if score >= 55 else "needs_remediation"
    )
    return {
        "score": score,
        "grade": grade,
        "verdict": verdict,
        "steady_state_held": bool(steady_state_held),
        "surprises_found": int(surprises_found),
        "notes": notes,
    }


def render_gameday_sheet(plan: dict[str, Any], result: dict[str, Any] | None = None) -> dict[str, Any]:
    """Render a clean Markdown chaos game-day sheet."""
    safety = validate_safety_gates(plan)
    scorecard = score_drill_result(**result) if isinstance(result, dict) and "steady_state_held" in result else None
    lines: list[str] = [
        f"# Chaos Game-Day Sheet: {plan.get('title', 'Untitled Drill')}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Target Service | `{plan.get('target_service', 'TBD')}` |",
        f"| Scenario | `{plan.get('scenario', 'custom')}` |",
        f"| Environment | `{plan.get('environment', 'staging')}` |",
        f"| Blast Radius | {plan.get('blast_radius_pct', 0)}% ({plan.get('duration_minutes', 0)} min) |",
        f"| Lead / Observer | {plan.get('lead', 'TBD')} / {plan.get('observer', 'TBD')} |",
        f"| Safety Gate | **`{'approved' if safety['approved'] else 'blocked'}`** |",
        "",
        "## Steady-State Hypothesis",
        str(plan.get("hypothesis", "TBD")),
        "",
        "## Abort Trigger & Kill Switch",
        f"- **Abort when:** {plan.get('abort_trigger', 'TBD')}",
        f"- **Kill switch:** {plan.get('kill_switch', 'TBD')}",
        "",
        "## Observed Signals",
    ]
    for sig in plan.get("signals", []):
        lines.append(f"- `{sig}`")
    if safety["blockers"]:
        lines.extend(["", "## Safety Gate Blockers"])
        for blk in safety["blockers"]:
            lines.append(f"- `{blk}`")
    if scorecard:
        lines.extend([
            "",
            "## Post-Drill Scorecard",
            f"- **Resilience Score:** {scorecard['score']}/100 (Grade {scorecard['grade']}, `{scorecard['verdict']}`)",
            f"- **Steady State Held:** {'yes' if scorecard['steady_state_held'] else 'no'}",
        ])
        for note in scorecard["notes"]:
            lines.append(f"- {note}")
    return {
        "markdown": "\n".join(lines) + "\n",
        "safety": safety,
        "scorecard": scorecard,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "list_fault_scenarios":
            result = list_fault_scenarios(str(payload.get("environment", "staging")))
        elif name == "create_gameday_plan":
            result = create_gameday_plan(
                title=payload["title"],
                scenario=payload["scenario"],
                target_service=payload["target_service"],
                environment=str(payload.get("environment", "staging")),
                blast_radius_pct=float(payload.get("blast_radius_pct", 5.0)),
                duration_minutes=int(payload.get("duration_minutes", 15)),
                hypothesis=str(payload.get("hypothesis", "")),
                abort_trigger=str(payload.get("abort_trigger", "")),
                kill_switch=str(payload.get("kill_switch", "Toggle chaos experiment flag OFF and restore baseline config.")),
                lead=str(payload.get("lead", "@sre-lead")),
                observer=str(payload.get("observer", "@oncall-observer")),
                peak_traffic=bool(payload.get("peak_traffic", False)),
                staging_verified=bool(payload.get("staging_verified", True)),
            )
        elif name == "validate_safety_gates":
            result = validate_safety_gates(payload["plan"])
        elif name == "score_drill_result":
            result = score_drill_result(
                steady_state_held=bool(payload["steady_state_held"]),
                detect_minutes=float(payload.get("detect_minutes", 3.0)),
                recover_minutes=float(payload.get("recover_minutes", 5.0)),
                abort_worked=bool(payload.get("abort_worked", True)),
                surprises_found=int(payload.get("surprises_found", 0)),
            )
        elif name == "render_gameday_sheet":
            result = render_gameday_sheet(payload["plan"], payload.get("result"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Resilience and chaos game-day skill")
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
