"""Pure-stdlib omnichannel notification routing, throttling, and dead-rule engine."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-channel-route-rules"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_routing",
        "description": "Evaluate an event against prioritized omnichannel routing and escalation rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event": {"type": "object"},
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["event", "rules"],
        },
    },
    {
        "name": "simulate_delivery_trace",
        "description": "Replay events enforcing dedupe windows, quiet-hours deferral, and throttle caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events", "rules"],
        },
    },
    {
        "name": "audit_dead_rules",
        "description": "Detect shadowed/unreachable rules, duplicates, and empty target channels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "diff_routing_rules",
        "description": "Diff two routing rule revisions for added, removed, and changed rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_rules": {"type": "array", "items": {"type": "object"}},
                "target_rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["base_rules", "target_rules"],
        },
    },
    {
        "name": "explain_channel_matrix",
        "description": "Summarize which channels and throttling policies cover each severity/category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
]


def _normalize_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(rules, list):
        raise ValueError("rules must be a list of rule objects")
    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(rules):
        if not isinstance(raw, dict):
            raise ValueError(f"Rule at index {idx} must be an object")
        rid = str(raw.get("id", f"rule_{idx + 1}")).strip()
        if rid in seen_ids:
            raise ValueError(f"Duplicate rule id: {rid!r}")
        seen_ids.add(rid)
        match = raw.get("match", {})
        if not isinstance(match, dict):
            raise ValueError(f"Rule '{rid}' match must be an object")
        channels = [str(c).strip().lower() for c in (raw.get("channels", []) or []) if str(c).strip()]
        out.append({
            "id": rid,
            "priority": int(raw.get("priority", 100)),
            "match": match,
            "channels": channels,
            "stop_on_match": bool(raw.get("stop_on_match", False)),
            "quiet_hours": raw.get("quiet_hours"),
            "bypass_quiet_hours": bool(raw.get("bypass_quiet_hours", False)),
            "dedupe_seconds": max(0, int(raw.get("dedupe_seconds", 0))),
            "throttle_per_hour": max(0, int(raw.get("throttle_per_hour", 0))),
            "escalation": raw.get("escalation"),
            "enabled": bool(raw.get("enabled", True)),
        })
    out.sort(key=lambda r: (r["priority"], r["id"]))
    return out


def _condition_matches(actual: Any, expected: Any) -> bool:
    if expected == "*":
        return True
    if isinstance(expected, list):
        return any(_condition_matches(actual, item) for item in expected)
    if isinstance(expected, dict):
        if "in" in expected and isinstance(expected["in"], list):
            return actual in expected["in"]
        if "prefix" in expected:
            return isinstance(actual, str) and actual.startswith(str(expected["prefix"]))
        if "contains" in expected:
            return isinstance(actual, str) and str(expected["contains"]).lower() in actual.lower()
        return False
    if isinstance(expected, str) and isinstance(actual, str) and ("*" in expected or "?" in expected):
        return fnmatch.fnmatchcase(actual.lower(), expected.lower())
    if isinstance(expected, str) and isinstance(actual, str):
        return actual.lower() == expected.lower()
    return actual == expected


def _rule_matches_event(rule: dict[str, Any], event: dict[str, Any]) -> bool:
    if not rule["enabled"]:
        return False
    for field, expected in rule["match"].items():
        if field not in event:
            return False
        if not _condition_matches(event[field], expected):
            return False
    return True


def _parse_ts(val: Any) -> datetime | None:
    if val is None or str(val).strip() == "":
        return None
    dt = datetime.fromisoformat(str(val).strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _in_quiet_hours(dt: datetime | None, spec: Any) -> bool:
    if dt is None or not isinstance(spec, dict):
        return False
    start_s = str(spec.get("start", "22:00"))
    end_s = str(spec.get("end", "08:00"))
    try:
        sh, sm = [int(x) for x in start_s.split(":", 1)]
        eh, em = [int(x) for x in end_s.split(":", 1)]
    except ValueError:
        return False
    cur = dt.hour * 60 + dt.minute
    q_start = sh * 60 + sm
    q_end = eh * 60 + em
    if q_start == q_end:
        return False
    if q_start < q_end:
        return q_start <= cur < q_end
    return cur >= q_start or cur < q_end


def _match_subsumes(broader: dict[str, Any], narrower: dict[str, Any]) -> bool:
    # Empty match dict matches everything
    if not broader:
        return True
    for k, b_val in broader.items():
        if k not in narrower:
            return False
        if b_val == "*":
            continue
        n_val = narrower[k]
        if b_val == n_val:
            continue
        if isinstance(b_val, str) and isinstance(n_val, str) and fnmatch.fnmatchcase(n_val.lower(), b_val.lower()):
            continue
        if isinstance(b_val, list) and n_val in b_val:
            continue
        return False
    return True


def evaluate_routing(event: dict[str, Any], rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate a single event against priority-ordered omnichannel routing rules."""
    if not isinstance(event, dict):
        raise ValueError("event must be an object")
    norm_rules = _normalize_rules(rules)

    matched_rules: list[dict[str, Any]] = []
    channels: list[str] = []
    escalations: list[Any] = []
    stopped_by: str | None = None

    for rule in norm_rules:
        if not _rule_matches_event(rule, event):
            continue
        matched_rules.append({
            "id": rule["id"],
            "priority": rule["priority"],
            "channels": rule["channels"],
            "stop_on_match": rule["stop_on_match"],
            "dedupe_seconds": rule["dedupe_seconds"],
            "throttle_per_hour": rule["throttle_per_hour"],
        })
        for ch in rule["channels"]:
            if ch not in channels:
                channels.append(ch)
        if rule["escalation"] is not None:
            escalations.append(rule["escalation"])
        if rule["stop_on_match"]:
            stopped_by = rule["id"]
            break

    return {
        "matched": bool(matched_rules),
        "matched_rule_ids": [r["id"] for r in matched_rules],
        "stopped_by": stopped_by,
        "channels": channels,
        "escalations": escalations,
        "matched_rules": matched_rules,
    }


def simulate_delivery_trace(events: list[dict[str, Any]], rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Replay events applying dedupe windows, quiet-hours deferral, and throttle caps."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of event objects")
    norm_rules = _normalize_rules(rules)
    rule_map = {r["id"]: r for r in norm_rules}

    last_seen_fp: dict[str, datetime] = {}
    channel_window: dict[str, list[datetime]] = {}
    trace: list[dict[str, Any]] = []
    counts = {"delivered": 0, "deduped": 0, "throttled": 0, "deferred_quiet_hours": 0, "unmatched": 0}

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            continue
        ev_id = str(ev.get("id", f"evt-{idx + 1}"))
        ts = _parse_ts(ev.get("timestamp"))
        routing = evaluate_routing(ev, norm_rules)
        if not routing["matched"]:
            counts["unmatched"] += 1
            trace.append({"event_id": ev_id, "status": "unmatched", "channels": []})
            continue

        fp_seed = str(ev.get("fingerprint") or json.dumps({k: v for k, v in ev.items() if k not in ("id", "timestamp")}, sort_keys=True))
        fp = hashlib.sha256(fp_seed.encode("utf-8")).hexdigest()[:12]

        delivered_ch: list[str] = []
        deferred_ch: list[str] = []
        throttled_ch: list[str] = []
        deduped = False

        for r_info in routing["matched_rules"]:
            rule = rule_map[r_info["id"]]
            if rule["dedupe_seconds"] > 0 and ts is not None:
                dedupe_key = f"{rule['id']}:{fp}"
                prev = last_seen_fp.get(dedupe_key)
                if prev is not None and abs((ts - prev).total_seconds()) < rule["dedupe_seconds"]:
                    deduped = True
                    continue
                last_seen_fp[dedupe_key] = ts

            in_quiet = _in_quiet_hours(ts, rule["quiet_hours"]) and not rule["bypass_quiet_hours"]
            for ch in rule["channels"]:
                if in_quiet:
                    if ch not in deferred_ch:
                        deferred_ch.append(ch)
                    continue
                if rule["throttle_per_hour"] > 0 and ts is not None:
                    hist = [t for t in channel_window.get(ch, []) if (ts - t).total_seconds() < 3600]
                    if len(hist) >= rule["throttle_per_hour"]:
                        if ch not in throttled_ch:
                            throttled_ch.append(ch)
                        channel_window[ch] = hist
                        continue
                    hist.append(ts)
                    channel_window[ch] = hist
                if ch not in delivered_ch:
                    delivered_ch.append(ch)

        if delivered_ch:
            status = "delivered"
        elif deferred_ch:
            status = "deferred_quiet_hours"
        elif throttled_ch:
            status = "throttled"
        elif deduped:
            status = "deduped"
        else:
            status = "unmatched"
        counts[status] += 1
        trace.append({
            "event_id": ev_id,
            "status": status,
            "matched_rules": routing["matched_rule_ids"],
            "delivered_channels": delivered_ch,
            "deferred_channels": deferred_ch,
            "throttled_channels": throttled_ch,
        })

    return {"total_events": len(events), "summary": counts, "trace": trace}


def audit_dead_rules(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect shadowed/unreachable rules, duplicates, and empty targets."""
    norm_rules = _normalize_rules(rules)
    dead_rules: list[dict[str, str]] = []
    empty_channel_rules: list[str] = []
    duplicate_match_rules: list[dict[str, str]] = []
    disabled_rules: list[str] = []

    for i, target in enumerate(norm_rules):
        if not target["enabled"]:
            disabled_rules.append(target["id"])
            continue
        if not target["channels"]:
            empty_channel_rules.append(target["id"])
        for j in range(i):
            earlier = norm_rules[j]
            if not earlier["enabled"]:
                continue
            if earlier["stop_on_match"] and _match_subsumes(earlier["match"], target["match"]):
                dead_rules.append({
                    "rule_id": target["id"],
                    "shadowed_by": earlier["id"],
                    "reason": f"Rule '{target['id']}' (p={target['priority']}) is unreachable due to '{earlier['id']}' (stop_on_match=True)",
                })
                break
            if earlier["match"] == target["match"] and earlier["channels"] == target["channels"]:
                duplicate_match_rules.append({
                    "rule_id": target["id"],
                    "duplicate_of": earlier["id"],
                })

    return {
        "total_rules": len(norm_rules),
        "dead_rules": dead_rules,
        "empty_channel_rules": empty_channel_rules,
        "duplicate_match_rules": duplicate_match_rules,
        "disabled_rules": disabled_rules,
        "clean": not (dead_rules or empty_channel_rules or duplicate_match_rules),
    }


def diff_routing_rules(base_rules: list[dict[str, Any]], target_rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare two routing rule sets for added, removed, and modified rules."""
    base_map = {r["id"]: r for r in _normalize_rules(base_rules)}
    target_map = {r["id"]: r for r in _normalize_rules(target_rules)}

    added = sorted(set(target_map) - set(base_map))
    removed = sorted(set(base_map) - set(target_map))
    modified: list[dict[str, Any]] = []

    for rid in sorted(set(base_map) & set(target_map)):
        b_rule = base_map[rid]
        t_rule = target_map[rid]
        changed_fields = [k for k in b_rule if b_rule[k] != t_rule[k]]
        if changed_fields:
            modified.append({"id": rid, "changed_fields": changed_fields})

    return {
        "added_rules": added,
        "removed_rules": removed,
        "modified_rules": modified,
        "total_changes": len(added) + len(removed) + len(modified),
    }


def explain_channel_matrix(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize channel coverage by severity and throttling configuration."""
    norm_rules = _normalize_rules(rules)
    by_channel: dict[str, dict[str, Any]] = {}
    by_severity: dict[str, list[str]] = {}

    for rule in norm_rules:
        if not rule["enabled"]:
            continue
        sev = rule["match"].get("severity", "any")
        sev_values = sev if isinstance(sev, list) else [str(sev)]
        for ch in rule["channels"]:
            entry = by_channel.setdefault(ch, {"rule_count": 0, "has_throttling": False, "has_dedupe": False, "severities": set()})
            entry["rule_count"] += 1
            if rule["throttle_per_hour"] > 0:
                entry["has_throttling"] = True
            if rule["dedupe_seconds"] > 0:
                entry["has_dedupe"] = True
            for sv in sev_values:
                entry["severities"].add(str(sv))
                by_severity.setdefault(str(sv), [])
                if ch not in by_severity[str(sv)]:
                    by_severity[str(sv)].append(ch)

    channel_summary = {
        ch: {**info, "severities": sorted(info["severities"])}
        for ch, info in sorted(by_channel.items())
    }
    return {
        "channel_count": len(channel_summary),
        "channels": channel_summary,
        "severity_to_channels": {k: sorted(v) for k, v in sorted(by_severity.items())},
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_routing":
            res = evaluate_routing(args["event"], args["rules"])
        elif tool_name == "simulate_delivery_trace":
            res = simulate_delivery_trace(args["events"], args["rules"])
        elif tool_name == "audit_dead_rules":
            res = audit_dead_rules(args["rules"])
        elif tool_name == "diff_routing_rules":
            res = diff_routing_rules(args["base_rules"], args["target_rules"])
        elif tool_name == "explain_channel_matrix":
            res = explain_channel_matrix(args["rules"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Omnichannel notification routing rule engine")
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
