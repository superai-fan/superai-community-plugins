"""Pure-stdlib pub/sub event bus router with wildcard matching, predicates, DLQ, and conflict audit."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-event-bus-router"

_VALID_DIALECTS = ("amqp", "mqtt")
_VALID_OPS = ("eq", "neq", "gt", "gte", "lt", "lte", "in", "contains", "exists", "regex")
_MISSING = object()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "match_topic",
        "description": "Match a concrete topic against an AMQP (*, #) or MQTT (+, #) wildcard pattern.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "pattern": {"type": "string"},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
            },
            "required": ["topic", "pattern"],
        },
    },
    {
        "name": "route_event",
        "description": "Route a single event through subscriptions with payload filters and DLQ fallback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event": {"type": "object"},
                "subscriptions": {"type": "array", "items": {"type": "object"}},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
                "dlq_topic": {"type": "string"},
            },
            "required": ["event", "subscriptions"],
        },
    },
    {
        "name": "simulate_stream",
        "description": "Simulate routing a stream of events with optional dedupe and DLQ capture.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "subscriptions": {"type": "array", "items": {"type": "object"}},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
                "dlq_topic": {"type": "string"},
                "dedupe_by_id": {"type": "boolean"},
            },
            "required": ["events", "subscriptions"],
        },
    },
    {
        "name": "audit_subscriptions",
        "description": "Audit subscriptions for syntax errors, duplicates, overlaps, and overly broad wildcards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscriptions": {"type": "array", "items": {"type": "object"}},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
            },
            "required": ["subscriptions"],
        },
    },
    {
        "name": "explain_route",
        "description": "Generate a detailed per-subscription match and predicate explanation trace for one event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event": {"type": "object"},
                "subscriptions": {"type": "array", "items": {"type": "object"}},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
                "dlq_topic": {"type": "string"},
            },
            "required": ["event", "subscriptions"],
        },
    },
]


def _separator(dialect: str) -> str:
    if dialect not in _VALID_DIALECTS:
        raise ValueError(f"dialect must be one of {_VALID_DIALECTS}")
    return "." if dialect == "amqp" else "/"


def _single_wild(dialect: str) -> str:
    return "*" if dialect == "amqp" else "+"


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _validate_pattern(pattern: str, dialect: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(pattern, str) or not pattern.strip():
        return ["pattern must be a non-empty string"]
    sep = _separator(dialect)
    parts = pattern.split(sep)
    if dialect == "mqtt":
        for idx, seg in enumerate(parts):
            if "#" in seg and (seg != "#" or idx != len(parts) - 1):
                errors.append(f"MQTT multi-level wildcard '#' must be alone in final segment: '{pattern}'")
            if "+" in seg and seg != "+":
                errors.append(f"MQTT single-level wildcard '+' must occupy whole segment: '{pattern}'")
    else:
        for seg in parts:
            if not seg:
                errors.append(f"empty segment in AMQP pattern: '{pattern}'")
            if ("*" in seg and seg != "*") or ("#" in seg and seg != "#"):
                errors.append(f"wildcard must occupy full segment in AMQP pattern: '{pattern}'")
    return errors


def _match_segments(topic_parts: list[str], pat_parts: list[str], single_wc: str) -> bool:
    m, n = len(pat_parts), len(topic_parts)
    dp = [[False] * (n + 1) for _ in range(m + 1)]
    dp[0][0] = True
    for i in range(1, m + 1):
        if pat_parts[i - 1] == "#":
            dp[i][0] = dp[i - 1][0]
    for i in range(1, m + 1):
        pat = pat_parts[i - 1]
        for j in range(1, n + 1):
            if pat == "#":
                dp[i][j] = dp[i - 1][j] or dp[i][j - 1] or dp[i - 1][j - 1]
            elif pat == single_wc or pat == topic_parts[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
    return dp[m][n]


def match_topic(topic: str, pattern: str, dialect: str = "amqp") -> dict[str, Any]:
    """Match a concrete topic against an AMQP or MQTT wildcard pattern."""
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("topic must be a non-empty string")
    pat_errors = _validate_pattern(pattern, dialect)
    if pat_errors:
        raise ValueError("; ".join(pat_errors))
    sep = _separator(dialect)
    single_wc = _single_wild(dialect)
    topic_parts = topic.split(sep)
    pat_parts = pattern.split(sep)
    matched = _match_segments(topic_parts, pat_parts, single_wc)
    wildcard_count = sum(1 for p in pat_parts if p in (single_wc, "#"))
    specificity = len(pat_parts) - wildcard_count
    return {
        "dialect": dialect,
        "topic": topic,
        "pattern": pattern,
        "matched": matched,
        "topic_segments": topic_parts,
        "pattern_segments": pat_parts,
        "has_wildcard": wildcard_count > 0,
        "specificity": specificity,
    }


def _get_nested(obj: Any, path: str) -> Any:
    current = obj
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return _MISSING
    return current


def _check_predicate(actual: Any, op: str, expected: Any) -> tuple[bool, str]:
    if op not in _VALID_OPS:
        raise ValueError(f"unsupported filter operator: {op}")
    if op == "exists":
        want = bool(expected)
        exists = actual is not _MISSING and actual is not None
        ok = exists == want
        return (ok, f"exists={exists} (expected {want})")
    if actual is _MISSING:
        return (False, "field missing from payload")
    if op == "eq":
        return (actual == expected, f"{actual!r} == {expected!r}")
    if op == "neq":
        return (actual != expected, f"{actual!r} != {expected!r}")
    if op in ("gt", "gte", "lt", "lte"):
        if not _is_number(actual) or not _is_number(expected):
            return (False, f"non-numeric comparison: {actual!r} {op} {expected!r}")
        lhs, rhs = float(actual), float(expected)
        ok = (
            lhs > rhs if op == "gt"
            else lhs >= rhs if op == "gte"
            else lhs < rhs if op == "lt"
            else lhs <= rhs
        )
        return (ok, f"{lhs} {op} {rhs}")
    if op == "in":
        ok = isinstance(expected, list) and actual in expected
        return (ok, f"{actual!r} in {expected!r}")
    if op == "contains":
        if isinstance(actual, (list, tuple, set)):
            ok = expected in actual
        elif isinstance(actual, str):
            ok = str(expected) in actual
        elif isinstance(actual, dict):
            ok = expected in actual
        else:
            ok = False
        return (ok, f"{actual!r} contains {expected!r}")
    if op == "regex":
        if actual is None:
            return (False, "null cannot match regex")
        ok = re.search(str(expected), str(actual)) is not None
        return (ok, f"{str(actual)!r} regex /{expected}/")
    return (False, f"unsupported operator '{op}'")


def _check_filters(payload: dict[str, Any], flt: dict[str, Any] | None) -> tuple[bool, list[dict[str, Any]]]:
    if not flt:
        return (True, [])
    if not isinstance(flt, dict):
        raise ValueError("subscription filter must be an object")
    checks: list[dict[str, Any]] = []
    passed_all = True
    for path, cond in flt.items():
        if isinstance(cond, dict):
            if len(cond) != 1:
                raise ValueError(f"filter for '{path}' must contain exactly one operator")
            op, expected = next(iter(cond.items()))
            op_name = str(op).strip().lower()
        else:
            op_name, expected = "eq", cond
        actual = _get_nested(payload, path)
        ok, reason = _check_predicate(actual, op_name, expected)
        checks.append({
            "field": path,
            "operator": op_name,
            "expected": expected,
            "actual": None if actual is _MISSING else actual,
            "matched": ok,
            "reason": reason,
        })
        if not ok:
            passed_all = False
    return (passed_all, checks)


def _route_single(
    event: dict[str, Any],
    subscriptions: list[dict[str, Any]],
    dialect: str,
    dlq_topic: str,
) -> dict[str, Any]:
    if not isinstance(event, dict) or "topic" not in event:
        raise ValueError("event must be an object containing 'topic'")
    if not isinstance(subscriptions, list):
        raise ValueError("subscriptions must be a list")

    topic = str(event["topic"])
    payload = event.get("payload", {})
    if not isinstance(payload, dict):
        raise ValueError("event payload must be an object")

    matched_targets: list[str] = []
    matched_ids: list[str] = []
    trace: list[dict[str, Any]] = []
    dropped_by: list[str] = []

    ordered = sorted(
        enumerate(subscriptions),
        key=lambda pair: (-float(pair[1].get("priority", 0)), pair[0]),
    )
    exclusive_hit = False

    for idx, sub in ordered:
        if not isinstance(sub, dict):
            raise ValueError(f"subscription[{idx}] must be an object")
        sub_id = str(sub.get("id") or f"sub_{idx + 1}")
        pattern = str(sub.get("pattern", ""))
        target = str(sub.get("target") or sub_id)
        action = str(sub.get("action", "deliver")).strip().lower()
        enabled = bool(sub.get("enabled", True))

        if not enabled:
            trace.append({"id": sub_id, "pattern": pattern, "status": "disabled", "checks": []})
            continue
        if exclusive_hit:
            trace.append({"id": sub_id, "pattern": pattern, "status": "skipped_exclusive", "checks": []})
            continue

        tm = match_topic(topic, pattern, dialect)
        if not tm["matched"]:
            trace.append({"id": sub_id, "pattern": pattern, "status": "topic_miss", "checks": []})
            continue

        filter_ok, checks = _check_filters(payload, sub.get("filter"))
        if not filter_ok:
            trace.append({"id": sub_id, "pattern": pattern, "status": "filter_miss", "checks": checks})
            continue

        if action == "drop":
            dropped_by.append(sub_id)
            trace.append({"id": sub_id, "pattern": pattern, "status": "dropped", "target": target, "checks": checks})
        else:
            matched_ids.append(sub_id)
            if target not in matched_targets:
                matched_targets.append(target)
            trace.append({"id": sub_id, "pattern": pattern, "status": "delivered", "target": target, "checks": checks})

        if bool(sub.get("stop_on_match", False)):
            exclusive_hit = True

    routed_to_dlq = not matched_targets and not dropped_by
    return {
        "event_id": event.get("id"),
        "topic": topic,
        "dialect": dialect,
        "targets": matched_targets,
        "matched_subscription_ids": matched_ids,
        "dropped_by": dropped_by,
        "fanout_count": len(matched_targets),
        "routed_to_dlq": routed_to_dlq,
        "dlq_topic": dlq_topic if routed_to_dlq else None,
        "trace": trace,
    }


def route_event(
    event: dict[str, Any],
    subscriptions: list[dict[str, Any]],
    dialect: str = "amqp",
    dlq_topic: str = "dlq.unrouted",
) -> dict[str, Any]:
    """Route one event through subscriptions and return targets plus DLQ status."""
    res = _route_single(event, subscriptions, dialect, dlq_topic)
    return {k: v for k, v in res.items() if k != "trace"}


def explain_route(
    event: dict[str, Any],
    subscriptions: list[dict[str, Any]],
    dialect: str = "amqp",
    dlq_topic: str = "dlq.unrouted",
) -> dict[str, Any]:
    """Explain step-by-step routing decisions for a single event."""
    return _route_single(event, subscriptions, dialect, dlq_topic)


def simulate_stream(
    events: list[dict[str, Any]],
    subscriptions: list[dict[str, Any]],
    dialect: str = "amqp",
    dlq_topic: str = "dlq.unrouted",
    dedupe_by_id: bool = True,
) -> dict[str, Any]:
    """Simulate routing a stream of events with optional deduplication and DLQ capture."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")

    seen_ids: set[str] = set()
    target_counts: dict[str, int] = {}
    dlq_events: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    duplicates = 0
    dropped = 0

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"event[{idx}] must be an object")
        ev_id = ev.get("id")
        if dedupe_by_id and ev_id is not None:
            key = str(ev_id)
            if key in seen_ids:
                duplicates += 1
                routes.append({"index": idx, "event_id": ev_id, "status": "duplicate_skipped", "targets": []})
                continue
            seen_ids.add(key)

        routed = route_event(ev, subscriptions, dialect, dlq_topic)
        routes.append({"index": idx, **routed})
        for tgt in routed["targets"]:
            target_counts[tgt] = target_counts.get(tgt, 0) + 1
        if routed["dropped_by"]:
            dropped += 1
        if routed["routed_to_dlq"]:
            dlq_events.append({
                "index": idx,
                "event_id": ev_id,
                "topic": routed["topic"],
                "dlq_topic": dlq_topic,
                "reason": "no_matching_subscription",
            })

    return {
        "dialect": dialect,
        "total_events": len(events),
        "processed_events": len(events) - duplicates,
        "duplicate_events": duplicates,
        "dropped_events": dropped,
        "dlq_count": len(dlq_events),
        "target_delivery_counts": target_counts,
        "dlq_events": dlq_events,
        "routes": routes,
    }


def _patterns_overlap(pat_a: str, pat_b: str, dialect: str) -> bool:
    sep = _separator(dialect)
    single_wc = _single_wild(dialect)
    a_parts = pat_a.split(sep)
    b_parts = pat_b.split(sep)
    memo: dict[tuple[int, int], bool] = {}

    def dfs(i: int, j: int) -> bool:
        if (i, j) in memo:
            return memo[(i, j)]
        if i == len(a_parts) and j == len(b_parts):
            return True
        if i == len(a_parts):
            return all(p == "#" for p in b_parts[j:])
        if j == len(b_parts):
            return all(p == "#" for p in a_parts[i:])
        pa, pb = a_parts[i], b_parts[j]
        res = False
        if pa == "#":
            res = dfs(i + 1, j) or dfs(i, j + 1) or dfs(i + 1, j + 1)
        elif pb == "#":
            res = dfs(i, j + 1) or dfs(i + 1, j) or dfs(i + 1, j + 1)
        elif pa == single_wc or pb == single_wc or pa == pb:
            res = dfs(i + 1, j + 1)
        memo[(i, j)] = res
        return res

    return dfs(0, 0)


def _pattern_subsumes(broader: str, narrower: str, dialect: str) -> bool:
    sep = _separator(dialect)
    single_wc = _single_wild(dialect)
    b_parts = broader.split(sep)
    n_parts = narrower.split(sep)
    memo: dict[tuple[int, int], bool] = {}

    def dfs(i: int, j: int) -> bool:
        if (i, j) in memo:
            return memo[(i, j)]
        if i == len(b_parts) and j == len(n_parts):
            return True
        if i == len(b_parts):
            return False
        if j == len(n_parts):
            return all(p == "#" for p in b_parts[i:])
        pb, pn = b_parts[i], n_parts[j]
        if pb == "#":
            res = dfs(i + 1, j) or dfs(i, j + 1) or dfs(i + 1, j + 1)
        elif pb == single_wc:
            res = pn != "#" and dfs(i + 1, j + 1)
        else:
            res = pb == pn and dfs(i + 1, j + 1)
        memo[(i, j)] = res
        return res

    return dfs(0, 0)


def audit_subscriptions(subscriptions: list[dict[str, Any]], dialect: str = "amqp") -> dict[str, Any]:
    """Audit subscriptions for syntax issues, duplicates, overlaps, and shadowing."""
    if not isinstance(subscriptions, list):
        raise ValueError("subscriptions must be a list")
    _separator(dialect)

    errors: list[str] = []
    warnings: list[dict[str, Any]] = []
    duplicates: list[dict[str, str]] = []
    overlaps: list[dict[str, str]] = []
    shadowed: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    valid_subs: list[tuple[str, dict[str, Any]]] = []

    for idx, sub in enumerate(subscriptions):
        if not isinstance(sub, dict):
            errors.append(f"subscription[{idx}] must be an object")
            continue
        sub_id = str(sub.get("id") or f"sub_{idx + 1}")
        if sub_id in seen_ids:
            errors.append(f"duplicate subscription id: '{sub_id}'")
        seen_ids.add(sub_id)
        pat = str(sub.get("pattern", ""))
        pat_errs = _validate_pattern(pat, dialect)
        if pat_errs:
            errors.extend(f"{sub_id}: {e}" for e in pat_errs)
            continue
        if pat == "#" and not sub.get("filter"):
            warnings.append({"id": sub_id, "code": "unfiltered_catch_all", "message": "unfiltered '#' catch-all may cause excessive fan-out"})
        valid_subs.append((sub_id, sub))

    ordered = sorted(
        enumerate(valid_subs),
        key=lambda p: (-float(p[1][1].get("priority", 0)), p[0]),
    )
    for i in range(len(ordered)):
        id_a, sub_a = ordered[i][1]
        pat_a = str(sub_a["pattern"])
        flt_a = sub_a.get("filter") or {}
        for j in range(i + 1, len(ordered)):
            id_b, sub_b = ordered[j][1]
            pat_b = str(sub_b["pattern"])
            flt_b = sub_b.get("filter") or {}
            if pat_a == pat_b and flt_a == flt_b and sub_a.get("target") == sub_b.get("target"):
                duplicates.append({"sub_a": id_a, "sub_b": id_b})
            if _patterns_overlap(pat_a, pat_b, dialect):
                overlaps.append({"sub_a": id_a, "sub_b": id_b})
            if bool(sub_a.get("stop_on_match", False)) and not flt_a and _pattern_subsumes(pat_a, pat_b, dialect):
                shadowed.append({"shadowed": id_b, "by": id_a, "reason": "preceding unfiltered stop_on_match subscription subsumes pattern"})

    return {
        "dialect": dialect,
        "subscription_count": len(subscriptions),
        "valid": len(errors) == 0,
        "clean": len(errors) == 0 and not duplicates and not shadowed and not warnings,
        "errors": errors,
        "warnings": warnings,
        "duplicates": duplicates,
        "overlaps": overlaps,
        "shadowed": shadowed,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "match_topic":
            result = match_topic(str(args["topic"]), str(args["pattern"]), str(args.get("dialect", "amqp")))
        elif tool_name == "route_event":
            result = route_event(
                args["event"],
                args["subscriptions"],
                str(args.get("dialect", "amqp")),
                str(args.get("dlq_topic", "dlq.unrouted")),
            )
        elif tool_name == "simulate_stream":
            result = simulate_stream(
                args["events"],
                args["subscriptions"],
                str(args.get("dialect", "amqp")),
                str(args.get("dlq_topic", "dlq.unrouted")),
                bool(args.get("dedupe_by_id", True)),
            )
        elif tool_name == "audit_subscriptions":
            result = audit_subscriptions(args["subscriptions"], str(args.get("dialect", "amqp")))
        elif tool_name == "explain_route":
            result = explain_route(
                args["event"],
                args["subscriptions"],
                str(args.get("dialect", "amqp")),
                str(args.get("dlq_topic", "dlq.unrouted")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Event bus topic routing simulator")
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
