"""Healthcheck & Readiness Probe Config QA - stdlib only.

Validates liveness, readiness, and startup probe configurations for timeout
overlaps, premature-kill windows, flapping risk, dependency isolation, and
computes detection/drain timelines.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-remote-health-qa"

_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

WORKLOAD_PRESETS: dict[str, dict[str, Any]] = {
    "fast_api": {
        "startup": {"path": "/health/startup", "period_seconds": 2, "timeout_seconds": 1, "failure_threshold": 15, "success_threshold": 1},
        "readiness": {"path": "/health/ready", "period_seconds": 5, "timeout_seconds": 2, "failure_threshold": 2, "success_threshold": 2, "checks_external_deps": True},
        "liveness": {"path": "/health/live", "period_seconds": 10, "timeout_seconds": 2, "failure_threshold": 3, "success_threshold": 1, "checks_external_deps": False},
    },
    "jvm_service": {
        "startup": {"path": "/actuator/health/liveness", "period_seconds": 5, "timeout_seconds": 2, "failure_threshold": 24, "success_threshold": 1},
        "readiness": {"path": "/actuator/health/readiness", "period_seconds": 10, "timeout_seconds": 3, "failure_threshold": 3, "success_threshold": 2, "checks_external_deps": True},
        "liveness": {"path": "/actuator/health/liveness", "period_seconds": 15, "timeout_seconds": 3, "failure_threshold": 3, "success_threshold": 1, "checks_external_deps": False},
    },
    "batch_worker": {
        "startup": {"path": "/health/startup", "period_seconds": 5, "timeout_seconds": 2, "failure_threshold": 12, "success_threshold": 1},
        "readiness": {"path": "/health/ready", "period_seconds": 10, "timeout_seconds": 3, "failure_threshold": 3, "success_threshold": 1, "checks_external_deps": True},
        "liveness": {"path": "/health/live", "period_seconds": 20, "timeout_seconds": 4, "failure_threshold": 4, "success_threshold": 1, "checks_external_deps": False},
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_probe_config",
        "description": "Audit liveness, readiness, and startup probe configs for premature-kill, flapping, timeout overlaps, and dependency leaks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "probes": {"type": "object", "description": "Dict containing optional startup, readiness, and liveness probe objects."},
                "expected_boot_sec": {"type": "number", "description": "Worst-case observed service boot time in seconds (default 20)."},
                "max_drain_sec": {"type": "number", "description": "Target upper bound to remove unhealthy pods via readiness (default 30)."},
            },
            "required": ["probes"],
        },
    },
    {
        "name": "compute_probe_timelines",
        "description": "Calculate worst-case startup allowance, unready drain latency, liveness kill delay, and recovery time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "probes": {"type": "object", "description": "Dict containing startup, readiness, and/or liveness probe objects."},
            },
            "required": ["probes"],
        },
    },
    {
        "name": "simulate_probe_sequence",
        "description": "Simulate a sequence of 'ok'/'fail' probe checks to track state changes and flapping count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outcomes": {"type": "array", "items": {"type": "string"}, "description": "Sequence of 'ok' or 'fail' results."},
                "failure_threshold": {"type": "integer", "description": "Consecutive fails to transition unhealthy (default 3)."},
                "success_threshold": {"type": "integer", "description": "Consecutive oks to transition healthy (default 1)."},
                "initial_healthy": {"type": "boolean", "description": "Initial probe state (default true)."},
            },
            "required": ["outcomes"],
        },
    },
    {
        "name": "recommend_probe_preset",
        "description": "Generate recommended startup/readiness/liveness probe presets sized to workload type and expected boot time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workload": {"type": "string", "enum": list(WORKLOAD_PRESETS.keys()), "description": "Service workload archetype."},
                "expected_boot_sec": {"type": "number", "description": "Expected p99 cold-start duration in seconds."},
            },
            "required": ["workload"],
        },
    },
]


def _probe_budget(probe: dict[str, Any] | None) -> dict[str, int] | None:
    if not isinstance(probe, dict):
        return None
    period = max(1, int(probe.get("period_seconds", 10)))
    timeout = max(1, int(probe.get("timeout_seconds", 1)))
    fail_thr = max(1, int(probe.get("failure_threshold", 3)))
    succ_thr = max(1, int(probe.get("success_threshold", 1)))
    init_delay = max(0, int(probe.get("initial_delay_seconds", 0)))
    return {
        "period": period,
        "timeout": timeout,
        "failure_threshold": fail_thr,
        "success_threshold": succ_thr,
        "initial_delay": init_delay,
        "worst_case_fail_sec": init_delay + (period * fail_thr),
        "worst_case_recover_sec": period * succ_thr,
    }


def compute_probe_timelines(probes: dict[str, Any]) -> dict[str, Any]:
    """Compute boot allowance, drain latency, kill time, and recovery timelines."""
    if not isinstance(probes, dict):
        raise ValueError("probes must be an object")

    st = _probe_budget(probes.get("startup"))
    rd = _probe_budget(probes.get("readiness"))
    lv = _probe_budget(probes.get("liveness"))

    boot_allowance = 0
    if st:
        boot_allowance = st["worst_case_fail_sec"]
    elif lv:
        boot_allowance = lv["worst_case_fail_sec"]

    return {
        "has_startup": st is not None,
        "has_readiness": rd is not None,
        "has_liveness": lv is not None,
        "max_boot_allowance_sec": boot_allowance,
        "readiness_drain_sec": (rd["period"] * rd["failure_threshold"]) if rd else None,
        "readiness_recover_sec": rd["worst_case_recover_sec"] if rd else None,
        "liveness_kill_sec": (lv["period"] * lv["failure_threshold"]) if lv else None,
        "startup_max_sec": st["worst_case_fail_sec"] if st else None,
    }


def audit_probe_config(
    probes: dict[str, Any],
    expected_boot_sec: float = 20.0,
    max_drain_sec: float = 30.0,
) -> dict[str, Any]:
    """Audit probe configurations for flapping, premature kills, and dependency leaks."""
    if not isinstance(probes, dict) or not probes:
        return {"passed": False, "findings": [{"rule_id": "RHQ-000", "severity": "HIGH", "probe": "", "message": "probes must be a non-empty object."}]}

    findings: list[dict[str, str]] = []

    def _add(rule_id: str, severity: str, probe: str, message: str) -> None:
        findings.append({"rule_id": rule_id, "severity": severity, "probe": probe, "message": message})

    timelines = compute_probe_timelines(probes)
    boot = max(0.0, float(expected_boot_sec))
    drain_cap = max(1.0, float(max_drain_sec))

    for pname in ("startup", "readiness", "liveness"):
        p = probes.get(pname)
        if not isinstance(p, dict):
            continue
        b = _probe_budget(p)
        assert b is not None
        if b["timeout"] >= b["period"]:
            _add("RHQ-001", "HIGH", pname, f"{pname}: timeout_seconds ({b['timeout']}s) >= period_seconds ({b['period']}s) causes overlapping checks.")
        if b["failure_threshold"] == 1:
            _add("RHQ-002", "MEDIUM", pname, f"{pname}: failure_threshold=1 risks flapping on single transient blip.")
        if pname == "liveness" and b["success_threshold"] != 1:
            _add("RHQ-003", "HIGH", pname, "liveness: success_threshold must be 1 for Kubernetes compatibility.")
        if pname == "liveness" and p.get("checks_external_deps", False):
            _add("RHQ-004", "HIGH", pname, "liveness checks external dependencies; DB/API outages will trigger cascading restart loops.")
        if pname == "readiness" and b["period"] * b["failure_threshold"] > drain_cap:
            _add("RHQ-005", "MEDIUM", pname, f"readiness drain window ({b['period'] * b['failure_threshold']}s) exceeds target ({drain_cap}s).")
        if pname == "startup" and b["period"] > 10:
            _add("RHQ-006", "LOW", pname, f"startup period ({b['period']}s) slows pod ready detection.")

    if not probes.get("readiness"):
        _add("RHQ-007", "MEDIUM", "readiness", "Missing readiness probe; traffic may hit uninitialized instances.")
    if not probes.get("liveness"):
        _add("RHQ-008", "LOW", "liveness", "Missing liveness probe; deadlocked processes will not auto-restart.")

    if timelines["max_boot_allowance_sec"] < boot:
        _add(
            "RHQ-009",
            "HIGH",
            "startup" if probes.get("startup") else "liveness",
            f"Boot allowance ({timelines['max_boot_allowance_sec']}s) is shorter than expected_boot_sec ({boot}s); premature kill loop risk.",
        )

    rd = _probe_budget(probes.get("readiness"))
    lv = _probe_budget(probes.get("liveness"))
    if rd and lv and (lv["period"] * lv["failure_threshold"]) <= (rd["period"] * rd["failure_threshold"]):
        _add("RHQ-010", "MEDIUM", "liveness", "liveness kill window should exceed readiness drain window so traffic stops before restart.")

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_sev = 0
    for f in findings:
        counts[f["severity"]] += 1
        max_sev = max(max_sev, _SEVERITY_RANK[f["severity"]])

    return {
        "passed": max_sev < _SEVERITY_RANK["HIGH"],
        "timelines": timelines,
        "counts": counts,
        "findings": findings,
    }


def simulate_probe_sequence(
    outcomes: list[str],
    failure_threshold: int = 3,
    success_threshold: int = 1,
    initial_healthy: bool = True,
) -> dict[str, Any]:
    """Simulate probe outcome sequences tracking transitions and flapping count."""
    if not isinstance(outcomes, list) or not outcomes:
        raise ValueError("outcomes must be a non-empty list")
    f_thr = max(1, int(failure_threshold))
    s_thr = max(1, int(success_threshold))

    healthy = bool(initial_healthy)
    consec_fail = 0
    consec_ok = 0
    transitions = 0
    trace: list[dict[str, Any]] = []

    for idx, raw in enumerate(outcomes, start=1):
        out = str(raw).strip().lower()
        if out not in ("ok", "fail"):
            raise ValueError(f"outcomes[{idx - 1}] must be 'ok' or 'fail'")
        changed = False
        if out == "ok":
            consec_ok += 1
            consec_fail = 0
            if not healthy and consec_ok >= s_thr:
                healthy = True
                transitions += 1
                changed = True
        else:
            consec_fail += 1
            consec_ok = 0
            if healthy and consec_fail >= f_thr:
                healthy = False
                transitions += 1
                changed = True
        trace.append({"step": idx, "outcome": out, "healthy": healthy, "transitioned": changed})

    return {
        "final_healthy": healthy,
        "transition_count": transitions,
        "flapping_detected": transitions >= 3,
        "trace": trace,
    }


def recommend_probe_preset(
    workload: str,
    expected_boot_sec: float | None = None,
) -> dict[str, Any]:
    """Return recommended probe presets sized to workload and boot time."""
    wl = str(workload or "").strip().lower()
    if wl not in WORKLOAD_PRESETS:
        raise ValueError(f"Unsupported workload '{wl}'")
    preset = {k: dict(v) for k, v in WORKLOAD_PRESETS[wl].items()}

    if expected_boot_sec is not None:
        boot = max(1.0, float(expected_boot_sec))
        st = preset["startup"]
        # Give 1.5x boot headroom rounded up to whole periods
        needed = math.ceil((boot * 1.5) / st["period_seconds"])
        st["failure_threshold"] = max(3, needed)

    return {
        "workload": wl,
        "probes": preset,
        "timelines": compute_probe_timelines(preset),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_probe_config":
        return audit_probe_config(
            probes=args["probes"],
            expected_boot_sec=args.get("expected_boot_sec", 20.0),
            max_drain_sec=args.get("max_drain_sec", 30.0),
        )
    if name == "compute_probe_timelines":
        return compute_probe_timelines(probes=args["probes"])
    if name == "simulate_probe_sequence":
        return simulate_probe_sequence(
            outcomes=args["outcomes"],
            failure_threshold=args.get("failure_threshold", 3),
            success_threshold=args.get("success_threshold", 1),
            initial_healthy=args.get("initial_healthy", True),
        )
    if name == "recommend_probe_preset":
        return recommend_probe_preset(
            workload=args["workload"],
            expected_boot_sec=args.get("expected_boot_sec"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Healthcheck & Readiness Probe Config QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
