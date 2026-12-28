"""Pure-stdlib workflow idempotency-key deduplication, conflict detection, and replay simulator."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-idempotency-ledger"

_VALID_OPS = ("begin", "complete", "fail", "submit")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_ledger",
        "description": "Replay idempotency-key events tracking in_flight/succeeded/failed states, TTL, and conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "ttl_sec": {"type": "number", "minimum": 1},
                "in_flight_timeout_sec": {"type": "number", "minimum": 1},
                "retry_on_failed": {"type": "boolean"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "Inspect events for payload-hash conflicts, missing keys, and concurrent duplicate bursts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "ttl_sec": {"type": "number", "minimum": 1},
                "in_flight_timeout_sec": {"type": "number", "minimum": 1},
            },
            "required": ["events"],
        },
    },
    {
        "name": "compute_replay_metrics",
        "description": "Calculate duplicate suppression rate, replay cache hits, and avoided executions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "ttl_sec": {"type": "number", "minimum": 1},
                "in_flight_timeout_sec": {"type": "number", "minimum": 1},
                "retry_on_failed": {"type": "boolean"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "prune_expired",
        "description": "Prune expired entries from a ledger snapshot at timestamp now_sec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "object"},
                "now_sec": {"type": "number"},
            },
            "required": ["ledger", "now_sec"],
        },
    },
    {
        "name": "audit_idempotency_policy",
        "description": "Audit an idempotency configuration for TTL, lease, scope, and failure-retry risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
]


def _payload_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _is_expired(entry: dict[str, Any], now_sec: float) -> bool:
    return now_sec >= float(entry["expires_at_sec"])


def simulate_ledger(
    events: list[dict[str, Any]],
    ttl_sec: float = 3600.0,
    in_flight_timeout_sec: float = 60.0,
    retry_on_failed: bool = True,
) -> dict[str, Any]:
    """Simulate a workflow idempotency ledger over an event sequence."""
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list of objects")
    if ttl_sec <= 0 or in_flight_timeout_sec <= 0:
        raise ValueError("ttl_sec and in_flight_timeout_sec must be > 0")

    ledger: dict[str, dict[str, Any]] = {}
    trace: list[dict[str, Any]] = []
    counts = {
        "executed": 0,
        "replayed_cached": 0,
        "conflict_in_flight": 0,
        "conflict_payload_mismatch": 0,
        "missing_key": 0,
        "retried_after_failure": 0,
        "retried_after_expiry": 0,
        "lease_recovered": 0,
        "completed": 0,
        "failed": 0,
    }
    peak_in_flight = 0

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"event[{idx}] must be an object")
        op = str(ev.get("op", "submit")).strip().lower()
        if op not in _VALID_OPS:
            raise ValueError(f"event[{idx}]: op must be one of {_VALID_OPS}")
        t_sec = float(ev.get("t_sec", idx))
        scope = str(ev.get("scope", "default")).strip()
        raw_key = str(ev.get("key", "")).strip()
        if not raw_key:
            counts["missing_key"] += 1
            trace.append({"index": idx, "t_sec": t_sec, "op": op, "key": "", "outcome": "missing_key"})
            continue

        ledger_key = f"{scope}:{raw_key}"
        ev_hash = _payload_hash(ev.get("payload", {})) if "payload" in ev else None
        entry = ledger.get(ledger_key)

        if op == "complete":
            if entry is None:
                trace.append({"index": idx, "t_sec": t_sec, "op": op, "key": raw_key, "outcome": "unknown_key"})
                continue
            entry["status"] = "succeeded"
            entry["updated_at_sec"] = t_sec
            entry["response"] = copy.deepcopy(ev.get("response", {"ok": True}))
            entry["expires_at_sec"] = t_sec + float(ev.get("ttl_sec", ttl_sec))
            counts["completed"] += 1
            trace.append({"index": idx, "t_sec": t_sec, "op": op, "key": raw_key, "outcome": "marked_succeeded"})
            continue

        if op == "fail":
            if entry is None:
                trace.append({"index": idx, "t_sec": t_sec, "op": op, "key": raw_key, "outcome": "unknown_key"})
                continue
            entry["status"] = "failed"
            entry["updated_at_sec"] = t_sec
            entry["response"] = copy.deepcopy(ev.get("response", {"error": "failed"}))
            entry["expires_at_sec"] = t_sec + float(ev.get("ttl_sec", ttl_sec))
            counts["failed"] += 1
            trace.append({"index": idx, "t_sec": t_sec, "op": op, "key": raw_key, "outcome": "marked_failed"})
            continue

        # Handle 'begin' or 'submit'.
        ev_ttl = float(ev.get("ttl_sec", ttl_sec))
        if entry is not None and not _is_expired(entry, t_sec):
            if ev_hash is not None and entry["payload_hash"] is not None and ev_hash != entry["payload_hash"]:
                counts["conflict_payload_mismatch"] += 1
                trace.append({
                    "index": idx,
                    "t_sec": t_sec,
                    "op": op,
                    "key": raw_key,
                    "outcome": "conflict_payload_mismatch",
                    "status_code": 422,
                })
                continue

            if entry["status"] == "succeeded":
                counts["replayed_cached"] += 1
                trace.append({
                    "index": idx,
                    "t_sec": t_sec,
                    "op": op,
                    "key": raw_key,
                    "outcome": "replayed_cached",
                    "status_code": 200,
                    "response": copy.deepcopy(entry["response"]),
                })
                continue

            if entry["status"] == "in_flight":
                age = t_sec - float(entry["updated_at_sec"])
                if age < in_flight_timeout_sec:
                    counts["conflict_in_flight"] += 1
                    trace.append({
                        "index": idx,
                        "t_sec": t_sec,
                        "op": op,
                        "key": raw_key,
                        "outcome": "conflict_in_flight",
                        "status_code": 409,
                    })
                    continue
                counts["lease_recovered"] += 1

            elif entry["status"] == "failed":
                if not retry_on_failed:
                    counts["replayed_cached"] += 1
                    trace.append({
                        "index": idx,
                        "t_sec": t_sec,
                        "op": op,
                        "key": raw_key,
                        "outcome": "replayed_failed",
                        "response": copy.deepcopy(entry["response"]),
                    })
                    continue
                counts["retried_after_failure"] += 1
        elif entry is not None and _is_expired(entry, t_sec):
            counts["retried_after_expiry"] += 1

        new_status = "in_flight"
        response = None
        if op == "submit":
            result_mode = str(ev.get("result", "ok")).strip().lower()
            if result_mode in ("ok", "succeeded", "success"):
                new_status = "succeeded"
                response = copy.deepcopy(ev.get("response", {"ok": True}))
                counts["completed"] += 1
            elif result_mode in ("fail", "failed", "error"):
                new_status = "failed"
                response = copy.deepcopy(ev.get("response", {"error": "failed"}))
                counts["failed"] += 1

        ledger[ledger_key] = {
            "scope": scope,
            "key": raw_key,
            "payload_hash": ev_hash,
            "status": new_status,
            "created_at_sec": t_sec,
            "updated_at_sec": t_sec,
            "expires_at_sec": t_sec + ev_ttl,
            "response": response,
            "attempts": (entry["attempts"] + 1) if entry else 1,
        }
        counts["executed"] += 1
        in_flight_now = sum(1 for v in ledger.values() if v["status"] == "in_flight" and not _is_expired(v, t_sec))
        peak_in_flight = max(peak_in_flight, in_flight_now)
        trace.append({
            "index": idx,
            "t_sec": t_sec,
            "op": op,
            "key": raw_key,
            "outcome": "executed",
            "status": new_status,
            "payload_hash": ev_hash,
        })

    return {
        "event_count": len(events),
        "unique_keys": len(ledger),
        "peak_in_flight": peak_in_flight,
        "counts": counts,
        "ledger": ledger,
        "trace": trace,
    }


def detect_conflicts(
    events: list[dict[str, Any]],
    ttl_sec: float = 3600.0,
    in_flight_timeout_sec: float = 60.0,
) -> dict[str, Any]:
    """Detect payload-hash mismatches, missing keys, and in-flight duplicate collisions."""
    sim = simulate_ledger(events, ttl_sec=ttl_sec, in_flight_timeout_sec=in_flight_timeout_sec)
    mismatches = [t for t in sim["trace"] if t["outcome"] == "conflict_payload_mismatch"]
    in_flight_hits = [t for t in sim["trace"] if t["outcome"] == "conflict_in_flight"]
    missing_keys = [t for t in sim["trace"] if t["outcome"] == "missing_key"]
    has_conflicts = bool(mismatches or in_flight_hits or missing_keys)
    return {
        "has_conflicts": has_conflicts,
        "payload_mismatch_count": len(mismatches),
        "in_flight_conflict_count": len(in_flight_hits),
        "missing_key_count": len(missing_keys),
        "payload_mismatches": mismatches,
        "in_flight_conflicts": in_flight_hits,
        "missing_keys": missing_keys,
    }


def compute_replay_metrics(
    events: list[dict[str, Any]],
    ttl_sec: float = 3600.0,
    in_flight_timeout_sec: float = 60.0,
    retry_on_failed: bool = True,
) -> dict[str, Any]:
    """Compute duplicate suppression rate, replay ratio, and avoided downstream executions."""
    sim = simulate_ledger(
        events,
        ttl_sec=ttl_sec,
        in_flight_timeout_sec=in_flight_timeout_sec,
        retry_on_failed=retry_on_failed,
    )
    c = sim["counts"]
    submissions = c["executed"] + c["replayed_cached"] + c["conflict_in_flight"] + c["conflict_payload_mismatch"]
    suppressed = c["replayed_cached"] + c["conflict_in_flight"] + c["conflict_payload_mismatch"]
    suppression_rate = (suppressed / submissions) if submissions > 0 else 0.0
    cache_hit_ratio = (c["replayed_cached"] / submissions) if submissions > 0 else 0.0
    return {
        "total_submissions": submissions,
        "executed_count": c["executed"],
        "avoided_executions": suppressed,
        "replayed_cached": c["replayed_cached"],
        "duplicate_suppression_rate": round(suppression_rate, 4),
        "cache_hit_ratio": round(cache_hit_ratio, 4),
        "conflict_rate": round((c["conflict_payload_mismatch"] + c["conflict_in_flight"]) / submissions, 4) if submissions > 0 else 0.0,
        "peak_in_flight": sim["peak_in_flight"],
    }


def prune_expired(ledger: dict[str, Any], now_sec: float) -> dict[str, Any]:
    """Evict expired entries from a ledger snapshot at timestamp now_sec."""
    if not isinstance(ledger, dict):
        raise ValueError("ledger must be an object")
    kept: dict[str, Any] = {}
    pruned_keys: list[str] = []
    for k, entry in ledger.items():
        if isinstance(entry, dict) and now_sec >= float(entry.get("expires_at_sec", float("inf"))):
            pruned_keys.append(k)
        else:
            kept[k] = entry
    total = len(ledger)
    ratio = (len(pruned_keys) / total) if total > 0 else 0.0
    return {
        "now_sec": float(now_sec),
        "before_count": total,
        "after_count": len(kept),
        "pruned_count": len(pruned_keys),
        "pruned_ratio": round(ratio, 4),
        "pruned_keys": pruned_keys,
        "ledger": kept,
    }


def audit_idempotency_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit an idempotency configuration for safety and reliability risks."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    ttl_sec = float(policy.get("ttl_sec", 0) or 0)
    lease_sec = float(policy.get("in_flight_timeout_sec", 0) or 0)
    if ttl_sec < 300:
        add("medium", "short_ttl", "ttl_sec < 300s may expire before delayed retries arrive.")
    if lease_sec <= 0:
        add("high", "missing_in_flight_timeout", "Set in_flight_timeout_sec to recover stuck in_flight keys.")
    if not bool(policy.get("verify_payload_hash", False)):
        add("high", "missing_payload_hash_check", "Compare payload SHA-256 hashes to prevent key-reuse corruption.")
    if not bool(policy.get("scoped_by_tenant", False)):
        add("medium", "unscoped_key_namespace", "Namespace idempotency keys by tenant/actor to prevent collisions.")
    if not bool(policy.get("store_response", False)):
        add("low", "response_not_cached", "Cache final response payload so replays return consistent outputs.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "simulate_ledger":
            result = simulate_ledger(
                events=args["events"],
                ttl_sec=float(args.get("ttl_sec", 3600.0)),
                in_flight_timeout_sec=float(args.get("in_flight_timeout_sec", 60.0)),
                retry_on_failed=bool(args.get("retry_on_failed", True)),
            )
        elif tool_name == "detect_conflicts":
            result = detect_conflicts(
                events=args["events"],
                ttl_sec=float(args.get("ttl_sec", 3600.0)),
                in_flight_timeout_sec=float(args.get("in_flight_timeout_sec", 60.0)),
            )
        elif tool_name == "compute_replay_metrics":
            result = compute_replay_metrics(
                events=args["events"],
                ttl_sec=float(args.get("ttl_sec", 3600.0)),
                in_flight_timeout_sec=float(args.get("in_flight_timeout_sec", 60.0)),
                retry_on_failed=bool(args.get("retry_on_failed", True)),
            )
        elif tool_name == "prune_expired":
            result = prune_expired(args["ledger"], float(args["now_sec"]))
        elif tool_name == "audit_idempotency_policy":
            result = audit_idempotency_policy(args["policy"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Idempotency key ledger and replay simulator")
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
