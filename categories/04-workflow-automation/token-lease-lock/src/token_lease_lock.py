"""Pure-stdlib distributed lease-lock, fencing-token, and clock-skew split-brain simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-token-lease-lock"

_VALID_OPS = ("acquire", "renew", "release", "write")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_leases",
        "description": "Simulate acquire/renew/release/write lock events under clock skew and fencing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "lease_ttl_ms": {"type": "number", "minimum": 1},
                "enforce_fencing": {"type": "boolean"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "check_fencing_invariants",
        "description": "Verify storage write logs for strictly non-decreasing fencing tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "writes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["writes"],
        },
    },
    {
        "name": "compute_clock_skew_risk",
        "description": "Evaluate lease TTL and renewal safety margins against clock skew and pauses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lease_ttl_ms": {"type": "number", "minimum": 1},
                "renew_interval_ms": {"type": "number", "minimum": 1},
                "max_clock_skew_ms": {"type": "number", "minimum": 0},
                "max_pause_ms": {"type": "number", "minimum": 0},
                "network_rtt_ms": {"type": "number", "minimum": 0},
            },
            "required": ["lease_ttl_ms", "renew_interval_ms"],
        },
    },
    {
        "name": "detect_contention_hotspots",
        "description": "Rank resource locks by rejected acquires, takeovers, and stale writes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "lease_ttl_ms": {"type": "number", "minimum": 1},
            },
            "required": ["events"],
        },
    },
    {
        "name": "audit_lease_policy",
        "description": "Audit a lease-lock policy for split-brain and missing fencing risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
]


def simulate_leases(
    events: list[dict[str, Any]],
    lease_ttl_ms: float = 5000.0,
    enforce_fencing: bool = True,
) -> dict[str, Any]:
    """Simulate distributed lease acquisition, renewal, takeover, and fenced writes."""
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list of objects")
    if lease_ttl_ms <= 0:
        raise ValueError("lease_ttl_ms must be > 0")

    locks: dict[str, dict[str, Any]] = {}
    highest_token_written: dict[str, int] = {}
    token_seq: dict[str, int] = {}
    trace: list[dict[str, Any]] = []
    counts = {
        "acquired": 0,
        "takeovers": 0,
        "renewed": 0,
        "released": 0,
        "acquire_rejected": 0,
        "renew_failed": 0,
        "writes_accepted": 0,
        "fenced_stale_writes_blocked": 0,
        "split_brain_writes_accepted": 0,
    }

    ordered = sorted(enumerate(events), key=lambda pair: (float(pair[1].get("t_ms", pair[0])), pair[0]))
    for idx, ev in ordered:
        op = str(ev.get("op", "")).strip().lower()
        if op not in _VALID_OPS:
            raise ValueError(f"event[{idx}]: op must be one of {_VALID_OPS}")
        lock_id = str(ev.get("lock_id", "default"))
        holder = str(ev.get("holder", "worker"))
        t_ms = float(ev.get("t_ms", idx))
        skew_ms = float(ev.get("clock_skew_ms", 0.0))
        eff_t = t_ms + skew_ms
        cur = locks.get(lock_id)
        expired = cur is not None and eff_t >= float(cur["expires_at_ms"])

        if op == "acquire":
            if cur is None or expired:
                was_takeover = cur is not None and expired and cur["holder"] != holder
                next_tok = token_seq.get(lock_id, 0) + 1
                token_seq[lock_id] = next_tok
                locks[lock_id] = {
                    "holder": holder,
                    "token": next_tok,
                    "acquired_at_ms": eff_t,
                    "expires_at_ms": eff_t + lease_ttl_ms,
                }
                counts["acquired"] += 1
                if was_takeover:
                    counts["takeovers"] += 1
                trace.append({
                    "lock_id": lock_id,
                    "t_ms": t_ms,
                    "op": op,
                    "holder": holder,
                    "outcome": "takeover_acquired" if was_takeover else "acquired",
                    "token": next_tok,
                    "expires_at_ms": round(eff_t + lease_ttl_ms, 2),
                })
            else:
                counts["acquire_rejected"] += 1
                trace.append({
                    "lock_id": lock_id,
                    "t_ms": t_ms,
                    "op": op,
                    "holder": holder,
                    "outcome": "rejected_held",
                    "current_holder": cur["holder"],
                })
        elif op == "renew":
            if cur is not None and not expired and cur["holder"] == holder:
                cur["expires_at_ms"] = eff_t + lease_ttl_ms
                counts["renewed"] += 1
                trace.append({
                    "lock_id": lock_id,
                    "t_ms": t_ms,
                    "op": op,
                    "holder": holder,
                    "outcome": "renewed",
                    "token": cur["token"],
                    "expires_at_ms": round(cur["expires_at_ms"], 2),
                })
            else:
                counts["renew_failed"] += 1
                trace.append({
                    "lock_id": lock_id,
                    "t_ms": t_ms,
                    "op": op,
                    "holder": holder,
                    "outcome": "renew_failed_lost_or_expired",
                })
        elif op == "release":
            if cur is not None and cur["holder"] == holder:
                locks.pop(lock_id, None)
                counts["released"] += 1
                trace.append({"lock_id": lock_id, "t_ms": t_ms, "op": op, "holder": holder, "outcome": "released"})
            else:
                trace.append({"lock_id": lock_id, "t_ms": t_ms, "op": op, "holder": holder, "outcome": "release_ignored"})
        elif op == "write":
            tok = int(ev.get("token", cur["token"] if (cur and cur["holder"] == holder) else 0))
            max_seen = highest_token_written.get(lock_id, 0)
            is_stale = tok < max_seen or (cur is not None and not expired and cur["holder"] != holder)
            if is_stale and enforce_fencing:
                counts["fenced_stale_writes_blocked"] += 1
                trace.append({
                    "lock_id": lock_id,
                    "t_ms": t_ms,
                    "op": op,
                    "holder": holder,
                    "token": tok,
                    "outcome": "blocked_stale_token",
                    "highest_token": max_seen,
                })
            else:
                if is_stale:
                    counts["split_brain_writes_accepted"] += 1
                    outcome = "split_brain_corrupt_write"
                else:
                    outcome = "write_accepted"
                counts["writes_accepted"] += 1
                highest_token_written[lock_id] = max(max_seen, tok)
                trace.append({
                    "lock_id": lock_id,
                    "t_ms": t_ms,
                    "op": op,
                    "holder": holder,
                    "token": tok,
                    "outcome": outcome,
                })

    return {
        "enforce_fencing": enforce_fencing,
        "lease_ttl_ms": lease_ttl_ms,
        "counts": counts,
        "highest_tokens": highest_token_written,
        "trace": trace,
    }


def check_fencing_invariants(writes: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify a storage write log preserves non-decreasing fencing tokens per resource."""
    if not isinstance(writes, list):
        raise ValueError("writes must be a list of objects")
    max_tok: dict[str, int] = {}
    violations: list[dict[str, Any]] = []
    for idx, w in enumerate(writes):
        lid = str(w.get("lock_id", "default"))
        tok = int(w.get("token", 0))
        prev = max_tok.get(lid, 0)
        if tok < prev:
            violations.append({
                "index": idx,
                "lock_id": lid,
                "token": tok,
                "previous_max_token": prev,
                "holder": str(w.get("holder", "")),
            })
        else:
            max_tok[lid] = tok
    return {
        "valid": len(violations) == 0,
        "write_count": len(writes),
        "violation_count": len(violations),
        "violations": violations,
    }


def compute_clock_skew_risk(
    lease_ttl_ms: float,
    renew_interval_ms: float,
    max_clock_skew_ms: float = 500.0,
    max_pause_ms: float = 1000.0,
    network_rtt_ms: float = 100.0,
) -> dict[str, Any]:
    """Evaluate lease TTL and renewal cadence against clock skew, GC pauses, and RTT."""
    if lease_ttl_ms <= 0 or renew_interval_ms <= 0:
        raise ValueError("lease_ttl_ms and renew_interval_ms must be > 0")
    worst_delay = max_clock_skew_ms * 2.0 + max_pause_ms + network_rtt_ms
    margin_ms = lease_ttl_ms - (renew_interval_ms + worst_delay)
    safe = margin_ms > 0 and renew_interval_ms < lease_ttl_ms * 0.5
    recommended_ttl = round((renew_interval_ms + worst_delay) * 1.5, 1)
    return {
        "lease_ttl_ms": lease_ttl_ms,
        "renew_interval_ms": renew_interval_ms,
        "worst_case_delay_ms": round(worst_delay, 2),
        "safety_margin_ms": round(margin_ms, 2),
        "safe": safe,
        "recommended_min_ttl_ms": recommended_ttl,
    }


def detect_contention_hotspots(events: list[dict[str, Any]], lease_ttl_ms: float = 5000.0) -> dict[str, Any]:
    """Rank locks by rejected acquires, takeovers, and stale writes."""
    sim = simulate_leases(events, lease_ttl_ms=lease_ttl_ms, enforce_fencing=True)
    stats: dict[str, dict[str, int]] = {}
    for row in sim["trace"]:
        lid = row["lock_id"]
        st = stats.setdefault(lid, {"rejected": 0, "takeovers": 0, "stale_blocked": 0, "total_events": 0})
        st["total_events"] += 1
        if row["outcome"] == "rejected_held":
            st["rejected"] += 1
        elif row["outcome"] == "takeover_acquired":
            st["takeovers"] += 1
        elif row["outcome"] == "blocked_stale_token":
            st["stale_blocked"] += 1

    ranked = sorted(
        [{"lock_id": k, **v, "contention_score": v["rejected"] + v["takeovers"] * 2 + v["stale_blocked"] * 3} for k, v in stats.items()],
        key=lambda r: (-r["contention_score"], r["lock_id"]),
    )
    return {"lock_count": len(ranked), "hotspots": ranked}


def audit_lease_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit lease-lock settings for split-brain and safety gaps."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    ttl = float(policy.get("lease_ttl_ms", 0) or 0)
    renew = float(policy.get("renew_interval_ms", 0) or 0)
    if not bool(policy.get("use_fencing_tokens", False)):
        add("high", "missing_fencing_tokens", "Enable monotonic fencing tokens on storage writes.")
    if ttl <= 0:
        add("high", "invalid_lease_ttl", "lease_ttl_ms must be > 0.")
    elif renew >= ttl * 0.5:
        add("medium", "tight_renewal_ratio", "Set renew_interval_ms < 50% of lease_ttl_ms for jitter headroom.")
    if not bool(policy.get("release_on_exit", False)):
        add("low", "no_explicit_release", "Explicitly release leases on shutdown to shorten failover delay.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "finding_count": len(findings), "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "simulate_leases":
            result = simulate_leases(args["events"], float(args.get("lease_ttl_ms", 5000.0)), bool(args.get("enforce_fencing", True)))
        elif tool_name == "check_fencing_invariants":
            result = check_fencing_invariants(args["writes"])
        elif tool_name == "compute_clock_skew_risk":
            result = compute_clock_skew_risk(
                float(args["lease_ttl_ms"]),
                float(args["renew_interval_ms"]),
                float(args.get("max_clock_skew_ms", 500.0)),
                float(args.get("max_pause_ms", 1000.0)),
                float(args.get("network_rtt_ms", 100.0)),
            )
        elif tool_name == "detect_contention_hotspots":
            result = detect_contention_hotspots(args["events"], float(args.get("lease_ttl_ms", 5000.0)))
        elif tool_name == "audit_lease_policy":
            result = audit_lease_policy(args["policy"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Lease lock and fencing-token simulator")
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
