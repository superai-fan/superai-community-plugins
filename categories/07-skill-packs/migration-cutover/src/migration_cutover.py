"""Pure-stdlib migration cutover playbook and reconciliation gate toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-migration-cutover"

_VALID_STRATEGIES = ("blue_green", "dual_write", "maintenance_window")
_FREEZE_KEYS = (
    "code_freeze_active",
    "backup_verified",
    "rollback_tested",
    "comms_sent",
    "bridge_staffed",
    "dashboards_open",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_cutover_plan",
        "description": "Generate a phased cutover plan for blue_green, dual_write, or maintenance_window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "strategy": {"type": "string", "enum": list(_VALID_STRATEGIES)},
                "window_minutes": {"type": "integer"},
                "lead": {"type": "string"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "check_reconciliation_gate",
        "description": "Verify source vs target row counts and checksum parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_rows": {"type": "integer"},
                "target_rows": {"type": "integer"},
                "source_checksum": {"type": "string"},
                "target_checksum": {"type": "string"},
                "max_drift_pct": {"type": "number"},
            },
            "required": ["source_rows", "target_rows"],
        },
    },
    {
        "name": "audit_freeze_checklist",
        "description": "Validate pre-cutover freeze checklist readiness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "checks": {"type": "object"},
            },
            "required": ["checks"],
        },
    },
    {
        "name": "evaluate_cutover_timers",
        "description": "Check elapsed cutover minutes against rollback and window limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "elapsed_minutes": {"type": "number"},
                "window_minutes": {"type": "number"},
                "rollback_trigger_minute": {"type": "number"},
                "reconciliation_passed": {"type": "boolean"},
            },
            "required": ["elapsed_minutes", "window_minutes"],
        },
    },
    {
        "name": "render_cutover_playbook",
        "description": "Render a clean Markdown migration cutover playbook.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "strategy": {"type": "string", "enum": list(_VALID_STRATEGIES)},
                "window_minutes": {"type": "integer"},
                "lead": {"type": "string"},
                "freeze_checks": {"type": "object"},
                "reconciliation": {"type": "object"},
            },
            "required": ["name"],
        },
    },
]


def build_cutover_plan(
    name: str,
    strategy: str = "blue_green",
    window_minutes: int = 60,
    lead: str = "@cutover-lead",
) -> dict[str, Any]:
    """Generate a phased cutover plan with rollback timer and comms milestones."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a non-empty string")
    strat = strategy.strip().lower()
    if strat not in _VALID_STRATEGIES:
        raise ValueError(f"strategy must be one of {_VALID_STRATEGIES}")
    win = max(15, int(window_minutes))
    rb_min = max(10, round(win * 0.65))

    if strat == "blue_green":
        steps = [
            "Deploy green stack and verify health/smoke probes with zero live traffic.",
            "Run final data sync and pass row-count + checksum reconciliation gate.",
            "Shift traffic 10% -> 50% -> 100% to green stack while watching error/latency SLIs.",
            "Keep blue stack warm through bake window for instant revert.",
            "Decommission blue stack only after bake sign-off.",
        ]
    elif strat == "dual_write":
        steps = [
            "Enable dual-write from application to both source and target.",
            "Backfill historical data in bounded batches without impacting peak SLIs.",
            "Run continuous reconciliation until row delta and checksum match cleanly.",
            "Flip reads progressively to target, then retire writes to legacy source.",
            "Archive legacy source snapshot after soak window.",
        ]
    else:
        steps = [
            "Broadcast maintenance-window start notice and switch service to read-only.",
            "Capture final snapshot and stop background writers.",
            "Apply cutover migration and run full reconciliation gate.",
            "Re-enable writes, run smoke verification, and lift read-only banner.",
            "Publish completion status notice and monitor SLIs.",
        ]

    comms = [
        {"offset": "T-24h", "message": f"Advance notice for {name.strip()} ({strat})."},
        {"offset": "T+0m", "message": "Cutover window started; bridge open."},
        {"offset": f"T+{rb_min}m", "message": "Go/no-go rollback checkpoint update."},
        {"offset": f"T+{win}m", "message": "Completion or rollback status update."},
    ]
    return {
        "name": name.strip(),
        "strategy": strat,
        "lead": lead,
        "window_minutes": win,
        "rollback_trigger_minute": rb_min,
        "steps": steps,
        "comms_milestones": comms,
        "freeze_keys": list(_FREEZE_KEYS),
    }


def check_reconciliation_gate(
    source_rows: int,
    target_rows: int,
    source_checksum: str = "",
    target_checksum: str = "",
    max_drift_pct: float = 0.0,
) -> dict[str, Any]:
    """Compare source and target row counts and checksums."""
    src = max(0, int(source_rows))
    tgt = max(0, int(target_rows))
    delta = tgt - src
    drift_pct = round((abs(delta) / max(1, src)) * 100.0, 4) if src > 0 or tgt > 0 else 0.0
    row_ok = drift_pct <= float(max_drift_pct)
    checksum_checked = bool(source_checksum.strip() and target_checksum.strip())
    checksum_ok = (source_checksum.strip().lower() == target_checksum.strip().lower()) if checksum_checked else True
    passed = row_ok and checksum_ok
    return {
        "status": "pass" if passed else "block",
        "source_rows": src,
        "target_rows": tgt,
        "row_delta": delta,
        "drift_pct": drift_pct,
        "checksum_checked": checksum_checked,
        "checksum_match": checksum_ok if checksum_checked else None,
        "passed": passed,
    }


def audit_freeze_checklist(checks: dict[str, Any]) -> dict[str, Any]:
    """Audit pre-cutover freeze checklist items."""
    if not isinstance(checks, dict):
        raise ValueError("checks must be an object")
    passed = [k for k in _FREEZE_KEYS if bool(checks.get(k, False))]
    missing = [k for k in _FREEZE_KEYS if not bool(checks.get(k, False))]
    score = round((len(passed) / len(_FREEZE_KEYS)) * 100)
    return {
        "ready": len(missing) == 0,
        "score": score,
        "passed": passed,
        "missing": missing,
    }


def evaluate_cutover_timers(
    elapsed_minutes: float,
    window_minutes: float,
    rollback_trigger_minute: float | None = None,
    reconciliation_passed: bool = False,
) -> dict[str, Any]:
    """Evaluate elapsed cutover minutes against rollback trigger and window limit."""
    elapsed = max(0.0, float(elapsed_minutes))
    window = max(1.0, float(window_minutes))
    rb_at = float(rollback_trigger_minute) if rollback_trigger_minute is not None else round(window * 0.65, 2)
    remaining = round(window - elapsed, 2)

    if elapsed >= rb_at and not reconciliation_passed:
        action = "trigger_rollback"
    elif elapsed > window:
        action = "trigger_rollback"
    elif elapsed >= rb_at * 0.85 and not reconciliation_passed:
        action = "hold"
    else:
        action = "proceed"

    return {
        "elapsed_minutes": elapsed,
        "window_minutes": window,
        "rollback_trigger_minute": rb_at,
        "remaining_minutes": remaining,
        "reconciliation_passed": bool(reconciliation_passed),
        "action": action,
    }


def render_cutover_playbook(
    name: str,
    strategy: str = "blue_green",
    window_minutes: int = 60,
    lead: str = "@cutover-lead",
    freeze_checks: dict[str, Any] | None = None,
    reconciliation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a crisp Markdown migration cutover playbook."""
    plan = build_cutover_plan(name, strategy=strategy, window_minutes=window_minutes, lead=lead)
    freeze = audit_freeze_checklist(freeze_checks or {}) if freeze_checks is not None else None
    recon = (
        check_reconciliation_gate(
            source_rows=reconciliation["source_rows"],
            target_rows=reconciliation["target_rows"],
            source_checksum=str(reconciliation.get("source_checksum", "")),
            target_checksum=str(reconciliation.get("target_checksum", "")),
            max_drift_pct=float(reconciliation.get("max_drift_pct", 0.0)),
        )
        if isinstance(reconciliation, dict) and "source_rows" in reconciliation and "target_rows" in reconciliation
        else None
    )

    lines = [
        f"# Migration Cutover Playbook: {plan['name']}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Strategy | `{plan['strategy']}` |",
        f"| Lead | {plan['lead']} |",
        f"| Window | `{plan['window_minutes']} min` |",
        f"| Rollback Trigger | **`T+{plan['rollback_trigger_minute']} min`** |",
    ]
    if freeze:
        lines.append(f"| Freeze Checklist | {'ready' if freeze['ready'] else 'incomplete'} ({freeze['score']}/100) |")
    if recon:
        lines.append(f"| Reconciliation Gate | **`{recon['status']}`** (delta {recon['row_delta']}) |")

    lines.extend(["", "## Cutover Steps"])
    for idx, step in enumerate(plan["steps"], start=1):
        lines.append(f"{idx}. {step}")

    lines.extend(["", "## Stakeholder Comms Milestones", "| Time | Update |", "| --- | --- |"])
    for cm in plan["comms_milestones"]:
        lines.append(f"| `{cm['offset']}` | {cm['message']} |")

    return {"markdown": "\n".join(lines) + "\n", "plan": plan, "freeze": freeze, "reconciliation": recon}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_cutover_plan":
            result = build_cutover_plan(
                payload["name"],
                str(payload.get("strategy", "blue_green")),
                int(payload.get("window_minutes", 60)),
                str(payload.get("lead", "@cutover-lead")),
            )
        elif name == "check_reconciliation_gate":
            result = check_reconciliation_gate(
                int(payload["source_rows"]),
                int(payload["target_rows"]),
                str(payload.get("source_checksum", "")),
                str(payload.get("target_checksum", "")),
                float(payload.get("max_drift_pct", 0.0)),
            )
        elif name == "audit_freeze_checklist":
            result = audit_freeze_checklist(payload["checks"])
        elif name == "evaluate_cutover_timers":
            result = evaluate_cutover_timers(
                float(payload["elapsed_minutes"]),
                float(payload["window_minutes"]),
                payload.get("rollback_trigger_minute"),
                bool(payload.get("reconciliation_passed", False)),
            )
        elif name == "render_cutover_playbook":
            result = render_cutover_playbook(
                name=payload["name"],
                strategy=str(payload.get("strategy", "blue_green")),
                window_minutes=int(payload.get("window_minutes", 60)),
                lead=str(payload.get("lead", "@cutover-lead")),
                freeze_checks=payload.get("freeze_checks"),
                reconciliation=payload.get("reconciliation"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Migration cutover playbook skill")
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
