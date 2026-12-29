"""Pure-stdlib distributed Two-Phase Commit (2PC) and Presumed-Abort simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-two-phase-commit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_2pc_tx",
        "description": "Simulate a 2PC transaction across prepare, vote, decision, and completion.",
        "input_schema": {
            "type": "object",
            "required": ["tx_id", "votes"],
            "properties": {
                "tx_id": {"type": "string"},
                "votes": {"type": "object"},
                "presumed_abort": {"type": "boolean"},
                "readonly_participants": {"type": "array"},
            },
        },
    },
    {
        "name": "simulate_coordinator_crash",
        "description": "Model coordinator crash point and determine participant recovery outcomes.",
        "input_schema": {
            "type": "object",
            "required": ["crash_stage", "participant_states"],
            "properties": {
                "crash_stage": {"type": "string"},
                "participant_states": {"type": "object"},
                "decision_logged": {"type": "string"},
                "presumed_abort": {"type": "boolean"},
            },
        },
    },
    {
        "name": "compare_presumed_abort",
        "description": "Compare durable log flushes and messages between classic 2PC and Presumed-Abort.",
        "input_schema": {
            "type": "object",
            "required": ["participant_count", "commit_count", "abort_count"],
            "properties": {
                "participant_count": {"type": "integer"},
                "commit_count": {"type": "integer"},
                "abort_count": {"type": "integer"},
            },
        },
    },
    {
        "name": "measure_blocking_window",
        "description": "Compute participant lock-hold blocking duration across prepare and decide phases.",
        "input_schema": {
            "type": "object",
            "required": ["participant_prepare_ms", "coordinator_decide_ms"],
            "properties": {
                "participant_prepare_ms": {"type": "object"},
                "coordinator_decide_ms": {"type": "number"},
                "outage_delay_ms": {"type": "number"},
                "network_rtt_ms": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_2pc_config",
        "description": "Audit 2PC configuration for timeout, WAL durability, and latency hazards.",
        "input_schema": {
            "type": "object",
            "required": ["config"],
            "properties": {
                "config": {"type": "object"},
            },
        },
    },
]

_VALID_VOTES = {"yes", "no", "timeout", "readonly"}
_CRASH_STAGES = {"before_prepare", "after_prepare_before_decision", "after_decision_logged", "during_commit_broadcast"}


def simulate_2pc_tx(args: dict[str, Any]) -> dict[str, Any]:
    """Execute a single 2PC transaction and return decision, messages, and WAL flushes."""
    tx_id = str(args.get("tx_id", "")).strip()
    if not tx_id:
        raise ValueError("tx_id is required")
    votes_raw = args.get("votes")
    if not isinstance(votes_raw, dict) or not votes_raw:
        raise ValueError("votes must be a non-empty mapping")
    presumed_abort = bool(args.get("presumed_abort", False))
    readonly_set = {str(p) for p in (args.get("readonly_participants") or [])}

    votes: dict[str, str] = {}
    for name, raw_vote in sorted(votes_raw.items()):
        v = str(raw_vote).lower()
        if v not in _VALID_VOTES:
            raise ValueError(f"invalid vote '{raw_vote}' for participant '{name}'")
        votes[str(name)] = "readonly" if str(name) in readonly_set else v

    no_votes = [p for p, v in votes.items() if v == "no"]
    timeouts = [p for p, v in votes.items() if v == "timeout"]
    writers = [p for p, v in votes.items() if v != "readonly"]
    decision = "commit" if (not no_votes and not timeouts) else "abort"

    # Durable WAL flushes:
    # Classic 2PC: coordinator logs commit/abort + end record; participants flush prepare + commit/abort.
    # Presumed-Abort: abort decision does not require forced coordinator abort/end log or abort ACKs.
    if decision == "commit":
        coord_flushes = 2  # commit + end
        part_flushes = len(writers) * 2  # prepare + commit
        phase2_msgs = len(writers) * 2  # commit + ack
    else:
        if presumed_abort:
            coord_flushes = 0
            part_flushes = sum(1 for p in writers if votes[p] == "yes")
            phase2_msgs = sum(1 for p in writers if votes[p] == "yes")
        else:
            coord_flushes = 2  # abort + end
            part_flushes = len(writers) * 2
            phase2_msgs = len(writers) * 2

    prepare_msgs = len(votes) * 2
    return {
        "tx_id": tx_id,
        "protocol": "presumed_abort" if presumed_abort else "classic_2pc",
        "decision": decision,
        "votes": votes,
        "abort_triggers": no_votes + timeouts,
        "readonly_count": len(votes) - len(writers),
        "message_count": prepare_msgs + phase2_msgs,
        "coordinator_wal_flushes": coord_flushes,
        "participant_wal_flushes": part_flushes,
        "wal_flushes": coord_flushes + part_flushes,
        "all_consistent": True,
    }


def simulate_coordinator_crash(args: dict[str, Any]) -> dict[str, Any]:
    """Determine which participants block vs resolve after a coordinator crash."""
    stage = str(args.get("crash_stage", "")).lower()
    if stage not in _CRASH_STAGES:
        raise ValueError(f"crash_stage must be one of {sorted(_CRASH_STAGES)}")
    states_raw = args.get("participant_states")
    if not isinstance(states_raw, dict) or not states_raw:
        raise ValueError("participant_states must be a non-empty mapping")
    decision_logged = args.get("decision_logged")
    presumed_abort = bool(args.get("presumed_abort", True))

    blocked: list[str] = []
    aborted: list[str] = []
    committed: list[str] = []

    for name, raw_state in sorted(states_raw.items()):
        st = str(raw_state).lower()
        pid = str(name)
        if st == "committed":
            committed.append(pid)
        elif st == "aborted":
            aborted.append(pid)
        elif stage == "before_prepare":
            aborted.append(pid)
        elif stage == "after_prepare_before_decision":
            if decision_logged == "commit":
                committed.append(pid)
            elif decision_logged == "abort" or presumed_abort:
                # Presumed-abort resolves missing decision record to abort once coordinator restarts.
                blocked.append(pid)
            else:
                blocked.append(pid)
        elif stage in {"after_decision_logged", "during_commit_broadcast"}:
            if decision_logged == "commit":
                committed.append(pid)
            elif decision_logged == "abort":
                aborted.append(pid)
            else:
                blocked.append(pid)

    return {
        "crash_stage": stage,
        "presumed_abort": presumed_abort,
        "decision_logged": decision_logged,
        "blocking_required": len(blocked) > 0,
        "blocked_participants": blocked,
        "resolved_committed": committed,
        "resolved_aborted": aborted,
        "consistency_preserved": not (committed and aborted),
    }


def compare_presumed_abort(args: dict[str, Any]) -> dict[str, Any]:
    """Compare total WAL flushes and messages between classic 2PC and Presumed-Abort."""
    n = int(args.get("participant_count", 0))
    commits = int(args.get("commit_count", 0))
    aborts = int(args.get("abort_count", 0))
    if n < 1 or commits < 0 or aborts < 0:
        raise ValueError("require participant_count >= 1 and counts >= 0")

    classic_flushes = (commits + aborts) * (2 + 2 * n)
    classic_msgs = (commits + aborts) * (4 * n)
    pa_commit_flushes = commits * (2 + 2 * n)
    pa_abort_flushes = aborts * max(0, n - 1)
    pa_flushes = pa_commit_flushes + pa_abort_flushes
    pa_msgs = commits * (4 * n) + aborts * (2 * n + max(0, n - 1))
    flush_savings = round((1.0 - pa_flushes / classic_flushes) * 100.0, 2) if classic_flushes > 0 else 0.0
    return {
        "participant_count": n,
        "classic_wal_flushes": classic_flushes,
        "presumed_abort_wal_flushes": pa_flushes,
        "wal_flush_savings_pct": flush_savings,
        "classic_messages": classic_msgs,
        "presumed_abort_messages": pa_msgs,
        "message_savings": classic_msgs - pa_msgs,
    }


def measure_blocking_window(args: dict[str, Any]) -> dict[str, Any]:
    """Compute lock-hold blocking duration per participant while waiting for decision."""
    prep_raw = args.get("participant_prepare_ms")
    if not isinstance(prep_raw, dict) or not prep_raw:
        raise ValueError("participant_prepare_ms must be a non-empty mapping")
    decide_ms = float(args.get("coordinator_decide_ms", 0.0))
    outage_ms = max(0.0, float(args.get("outage_delay_ms", 0.0)))
    rtt_ms = max(0.0, float(args.get("network_rtt_ms", 5.0)))
    if decide_ms < 0.0:
        raise ValueError("coordinator_decide_ms must be >= 0")

    preps = {str(k): max(0.0, float(v)) for k, v in prep_raw.items()}
    slowest_prepare = max(preps.values())
    per_part: dict[str, float] = {}
    for name, p_ms in sorted(preps.items()):
        wait_for_peers = slowest_prepare - p_ms
        total_hold = wait_for_peers + decide_ms + outage_ms + rtt_ms
        per_part[name] = round(total_hold, 2)

    return {
        "slowest_prepare_ms": round(slowest_prepare, 2),
        "max_blocking_window_ms": max(per_part.values()),
        "avg_blocking_window_ms": round(sum(per_part.values()) / len(per_part), 2),
        "per_participant_hold_ms": per_part,
    }


def audit_2pc_config(args: dict[str, Any]) -> dict[str, Any]:
    """Audit 2PC configuration dictionary for operational resilience risks."""
    cfg = args.get("config")
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    if not cfg.get("prepare_timeout_ms"):
        findings.append({"severity": "high", "issue": "missing_prepare_timeout", "detail": "participants may block indefinitely waiting for vote"})
        score -= 28
    if not cfg.get("durable_coordinator_wal", False):
        findings.append({"severity": "high", "issue": "non_durable_wal", "detail": "coordinator crash loses commit/abort decision records"})
        score -= 32
    if cfg.get("cross_region", False):
        findings.append({"severity": "medium", "issue": "cross_region_2pc", "detail": "WAN RTT magnifies prepared lock-hold windows"})
        score -= 16
    if not cfg.get("presumed_abort", False):
        findings.append({"severity": "low", "issue": "classic_2pc_overhead", "detail": "presumed_abort reduces WAL flushes and messages on aborts"})
        score -= 8
    if int(cfg.get("participant_count", 2)) > 8:
        findings.append({"severity": "medium", "issue": "wide_2pc_fanout", "detail": "more than 8 synchronous 2PC participants raises abort probability"})
        score -= 14

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "simulate_2pc_tx": simulate_2pc_tx,
    "simulate_coordinator_crash": simulate_coordinator_crash,
    "compare_presumed_abort": compare_presumed_abort,
    "measure_blocking_window": measure_blocking_window,
    "audit_2pc_config": audit_2pc_config,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
