"""GameDay Chaos Drill & Tabletop Script Kit (演练剧本与故障桌面推演生成器).

Pure Python 3.12 standard-library plugin providing:
- Structured GameDay tabletop drill generation from service specs & scenarios
- Time-boxed inject timelines with explicit safety and abort guardrails
- Observer verification checklists and role assignments
- Post-drill debrief scoring against MTTD/MTTR/comms SLA targets
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-runbook-drill-gen"

_SCENARIOS: dict[str, dict[str, Any]] = {
    "dependency_outage": {
        "title": "Upstream Dependency Outage",
        "severity": "SEV-1",
        "symptom": "Elevated 5xx responses and connection timeouts toward downstream dependency.",
        "expected_signals": ["5xx error-rate alert", "downstream timeout panel spike", "circuit breaker open log"],
        "mitigation_hints": ["Engage circuit breaker or cached fallback", "Confirm blast radius across callers", "Post customer status notice"],
        "abort_condition": "Unintended production impact exceeds 1% error budget or active real incident begins.",
    },
    "latency_spike": {
        "title": "Tail Latency Degradation (p99 Spike)",
        "severity": "SEV-2",
        "symptom": "p99 response latency climbs 5x while error rates remain initially low.",
        "expected_signals": ["p99 latency SLO burn warning", "worker queue depth growth", "thread pool saturation"],
        "mitigation_hints": ["Scale read replicas or worker pool", "Enable rate throttling for non-critical callers", "Capture flame/span sample"],
        "abort_condition": "Customer-facing checkout/core SLO drops below threshold for >3 consecutive minutes.",
    },
    "bad_deploy": {
        "title": "Faulty Configuration / Bad Release Rollout",
        "severity": "SEV-1",
        "symptom": "Regressions appear immediately after a canary or staged rollout wave.",
        "expected_signals": ["canary vs baseline diff alert", "crash-loop restart count", "deploy correlation marker"],
        "mitigation_hints": ["Halt progressive rollout immediately", "Roll back to last known-good version", "Verify synthetic probes recover"],
        "abort_condition": "Rollback command fails or state migration cannot be safely reversed.",
    },
    "quota_exhaustion": {
        "title": "Rate Limit / Quota Exhaustion",
        "severity": "SEV-2",
        "symptom": "Surge in HTTP 429 responses causing queued retries and cascading delays.",
        "expected_signals": ["429 ratio spike", "retry amplification metric", "token/budget burn alert"],
        "mitigation_hints": ["Apply jittered backoff and retry caps", "Shed low-priority batch jobs", "Request temporary quota bump"],
        "abort_condition": "Retry storm risks affecting unrelated tenant pools.",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_drill_script",
        "description": "Compile a service spec and scenario into a GameDay tabletop drill script.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "scenario": {"type": "string", "enum": list(_SCENARIOS.keys()), "default": "dependency_outage"},
                "dependencies": {"type": "array", "items": {"type": "string"}},
                "duration_minutes": {"type": "integer", "default": 45},
                "severity_override": {"type": "string", "default": ""},
            },
            "required": ["service_name"],
        },
    },
    {
        "name": "build_inject_timeline",
        "description": "Produce a minute-by-minute inject timeline with safety abort criteria.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "scenario": {"type": "string", "enum": list(_SCENARIOS.keys()), "default": "dependency_outage"},
                "duration_minutes": {"type": "integer", "default": 45},
            },
            "required": ["service_name"],
        },
    },
    {
        "name": "score_drill_debrief",
        "description": "Score post-drill MTTD, triage, mitigation, and comms metrics against SLA targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mttd_minutes": {"type": "number"},
                "triage_minutes": {"type": "number"},
                "mttr_minutes": {"type": "number"},
                "comms_minutes": {"type": "number"},
                "checklist_passed": {"type": "integer"},
                "checklist_total": {"type": "integer"},
            },
            "required": ["mttd_minutes", "triage_minutes", "mttr_minutes", "comms_minutes", "checklist_passed", "checklist_total"],
        },
    },
    {
        "name": "render_drill_markdown",
        "description": "Render the complete GameDay script, timeline, and observer checklist as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "scenario": {"type": "string", "enum": list(_SCENARIOS.keys()), "default": "dependency_outage"},
                "dependencies": {"type": "array", "items": {"type": "string"}},
                "duration_minutes": {"type": "integer", "default": 45},
            },
            "required": ["service_name"],
        },
    },
]


def _get_scenario(name: str) -> dict[str, Any]:
    key = name.strip().lower()
    if key not in _SCENARIOS:
        raise ValueError(f"Unsupported scenario: {name}")
    return _SCENARIOS[key]


def build_inject_timeline(
    service_name: str,
    scenario: str = "dependency_outage",
    duration_minutes: int = 45,
) -> dict[str, Any]:
    """Generate a time-boxed inject timeline with abort guardrails."""
    if not str(service_name).strip():
        raise ValueError("service_name must be non-empty")
    if duration_minutes < 15:
        raise ValueError("duration_minutes must be at least 15")
    sc = _get_scenario(scenario)

    t_inject = max(2, duration_minutes // 9)
    t_esc = max(t_inject + 5, duration_minutes // 3)
    t_mit = max(t_esc + 5, (duration_minutes * 2) // 3)
    t_rec = max(t_mit + 3, duration_minutes - 8)

    events = [
        {"minute": 0, "phase": "Briefing", "actor": "Facilitator", "action": f"Confirm scope, roles, and abort criteria for {service_name}."},
        {"minute": t_inject, "phase": "Inject-1", "actor": "Facilitator", "action": f"Trigger simulated symptom: {sc['symptom']}"},
        {"minute": t_esc, "phase": "Inject-2", "actor": "Facilitator", "action": "Introduce secondary question: stakeholder asks for ETA and blast radius."},
        {"minute": t_mit, "phase": "Mitigation", "actor": "Incident Commander", "action": f"Execute containment: {sc['mitigation_hints'][0]}."},
        {"minute": t_rec, "phase": "Recovery Check", "actor": "Observer", "action": "Confirm synthetic checks green and alert volume returns to baseline."},
        {"minute": duration_minutes, "phase": "Debrief", "actor": "All", "action": "Capture timeline gaps, alert blind spots, and follow-up action items."},
    ]
    return {
        "service_name": service_name,
        "scenario": scenario,
        "duration_minutes": duration_minutes,
        "abort_condition": sc["abort_condition"],
        "events": events,
    }


def generate_drill_script(
    service_name: str,
    scenario: str = "dependency_outage",
    dependencies: list[str] | None = None,
    duration_minutes: int = 45,
    severity_override: str = "",
) -> dict[str, Any]:
    """Compile a full GameDay tabletop drill script and observer checklist."""
    sc = _get_scenario(scenario)
    deps = [str(d).strip() for d in (dependencies or []) if str(d).strip()]
    target_dep = deps[0] if deps else "Primary Downstream"
    timeline = build_inject_timeline(service_name, scenario=scenario, duration_minutes=duration_minutes)

    observer_checklist = [
        {"id": "OBS-1", "phase": "Detect", "item": f"Alert fires and is acknowledged within 5m ({sc['expected_signals'][0]})."},
        {"id": "OBS-2", "phase": "Triage", "item": f"Responder isolates affected component ({service_name} -> {target_dep})."},
        {"id": "OBS-3", "phase": "Mitigate", "item": f"Team applies mitigation ({sc['mitigation_hints'][0]})."},
        {"id": "OBS-4", "phase": "Comms", "item": "First stakeholder status update sent within 15m with clear next update time."},
        {"id": "OBS-5", "phase": "Verify", "item": "Recovery confirmed using independent health checks before declaring resolved."},
    ]

    return {
        "service_name": service_name,
        "scenario": scenario,
        "title": f"GameDay: {sc['title']} ({service_name})",
        "severity": severity_override.strip() or sc["severity"],
        "target_dependency": target_dep,
        "dependencies": deps,
        "roles": ["Facilitator", "Incident Commander", "Operations Lead", "Comms Lead", "Observer"],
        "expected_signals": list(sc["expected_signals"]),
        "mitigation_hints": list(sc["mitigation_hints"]),
        "abort_condition": sc["abort_condition"],
        "timeline": timeline["events"],
        "observer_checklist": observer_checklist,
    }


def score_drill_debrief(
    mttd_minutes: float,
    triage_minutes: float,
    mttr_minutes: float,
    comms_minutes: float,
    checklist_passed: int,
    checklist_total: int,
) -> dict[str, Any]:
    """Score post-drill timing and checklist performance against SLA benchmarks."""
    if checklist_total <= 0 or checklist_passed < 0 or checklist_passed > checklist_total:
        raise ValueError("Invalid checklist_passed / checklist_total counts")
    for label, val in (("mttd", mttd_minutes), ("triage", triage_minutes), ("mttr", mttr_minutes), ("comms", comms_minutes)):
        if val < 0:
            raise ValueError(f"{label}_minutes must be non-negative")

    def _band_score(actual: float, target: float, weight: float) -> float:
        if actual <= target:
            return weight
        ratio = target / max(actual, 0.01)
        return round(weight * max(0.0, min(1.0, ratio)), 2)

    s_mttd = _band_score(mttd_minutes, 5.0, 20.0)
    s_triage = _band_score(triage_minutes, 10.0, 20.0)
    s_mttr = _band_score(mttr_minutes, 30.0, 25.0)
    s_comms = _band_score(comms_minutes, 15.0, 15.0)
    s_chk = round((checklist_passed / checklist_total) * 20.0, 2)

    total = round(s_mttd + s_triage + s_mttr + s_comms + s_chk, 1)
    grade = "A" if total >= 90 else ("B" if total >= 75 else ("C" if total >= 60 else "D"))
    gaps: list[str] = []
    if mttd_minutes > 5.0:
        gaps.append(f"MTTD ({mttd_minutes:g}m) exceeded 5m target — tune alert thresholds.")
    if triage_minutes > 10.0:
        gaps.append(f"Triage ({triage_minutes:g}m) exceeded 10m target — sharpen dashboards/runbooks.")
    if mttr_minutes > 30.0:
        gaps.append(f"MTTR ({mttr_minutes:g}m) exceeded 30m target — automate rollback or fallback.")
    if comms_minutes > 15.0:
        gaps.append(f"Comms ({comms_minutes:g}m) exceeded 15m target — prepare status templates.")
    if checklist_passed < checklist_total:
        gaps.append(f"Checklist completion {checklist_passed}/{checklist_total} — review missed observer items.")

    return {
        "score": total,
        "grade": grade,
        "breakdown": {
            "mttd": s_mttd,
            "triage": s_triage,
            "mttr": s_mttr,
            "comms": s_comms,
            "checklist": s_chk,
        },
        "improvement_actions": gaps,
    }


def render_drill_markdown(
    service_name: str,
    scenario: str = "dependency_outage",
    dependencies: list[str] | None = None,
    duration_minutes: int = 45,
) -> dict[str, Any]:
    """Render the complete GameDay script and observer checklist as Markdown."""
    script = generate_drill_script(service_name, scenario=scenario, dependencies=dependencies, duration_minutes=duration_minutes)
    lines = [
        f"# {script['title']}",
        "",
        f"- **Severity:** `{script['severity']}` | **Target Dependency:** `{script['target_dependency']}`",
        f"- **Roles:** {', '.join(script['roles'])}",
        f"- **Abort Condition:** {script['abort_condition']}",
        "",
        "## Inject Timeline",
        "",
        "| Minute | Phase | Actor | Action |",
        "| ---: | --- | --- | --- |",
    ]
    for ev in script["timeline"]:
        lines.append(f"| T+{ev['minute']}m | `{ev['phase']}` | {ev['actor']} | {ev['action']} |")
    lines.extend(["", "## Observer Checklist", ""])
    for item in script["observer_checklist"]:
        lines.append(f"- [ ] **[{item['id']} · {item['phase']}]** {item['item']}")
    return {"title": script["title"], "severity": script["severity"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "generate_drill_script":
        return generate_drill_script(
            service_name=args.get("service_name", ""),
            scenario=args.get("scenario", "dependency_outage"),
            dependencies=args.get("dependencies"),
            duration_minutes=int(args.get("duration_minutes", 45)),
            severity_override=args.get("severity_override", ""),
        )
    if name == "build_inject_timeline":
        return build_inject_timeline(
            service_name=args.get("service_name", ""),
            scenario=args.get("scenario", "dependency_outage"),
            duration_minutes=int(args.get("duration_minutes", 45)),
        )
    if name == "score_drill_debrief":
        return score_drill_debrief(
            mttd_minutes=float(args.get("mttd_minutes", 0)),
            triage_minutes=float(args.get("triage_minutes", 0)),
            mttr_minutes=float(args.get("mttr_minutes", 0)),
            comms_minutes=float(args.get("comms_minutes", 0)),
            checklist_passed=int(args.get("checklist_passed", 0)),
            checklist_total=int(args.get("checklist_total", 1)),
        )
    if name == "render_drill_markdown":
        return render_drill_markdown(
            service_name=args.get("service_name", ""),
            scenario=args.get("scenario", "dependency_outage"),
            dependencies=args.get("dependencies"),
            duration_minutes=int(args.get("duration_minutes", 45)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="GameDay Chaos Drill & Tabletop Script Kit CLI")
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
