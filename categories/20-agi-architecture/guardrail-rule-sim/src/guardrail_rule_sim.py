"""Defensive input/output guardrail rule pipeline simulator, conflict auditor, and latency budgeter."""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-guardrail-rule-sim"

VALID_ACTIONS = frozenset({"allow", "deny", "redact", "escalate", "log"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_pipeline",
        "description": "Simulate an ordered guardrail rule pipeline (allow, deny, redact, escalate, log) against text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "rules": {"type": "array", "items": {"type": "object"}},
                "stage": {"type": "string", "enum": ["input", "output", "both"], "default": "both"},
                "default_action": {"type": "string", "enum": ["allow", "deny"], "default": "allow"},
            },
            "required": ["text", "rules"],
        },
    },
    {
        "name": "audit_rules",
        "description": "Audit guardrail rules for duplicate IDs, invalid regexes, conflicting actions, and shadowed patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "simulate_latency_budget",
        "description": "Estimate mean and p95 latency overhead of a guardrail pipeline across sample payloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array", "items": {"type": "object"}},
                "p95_budget_ms": {"type": "number", "default": 50.0},
            },
            "required": ["samples", "rules"],
        },
    },
    {
        "name": "reorder_for_latency",
        "description": "Suggest a lower-latency rule order placing fast high-hit deny rules before slower checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(math.ceil(pct * len(ordered))) - 1))
    return ordered[idx]


def _normalize_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(rules, list) or not rules:
        raise ValueError("rules must be a non-empty list")
    norm = []
    for idx, rule in enumerate(rules):
        action = str(rule.get("action", "log")).lower()
        if action not in VALID_ACTIONS:
            raise ValueError(f"unsupported rule action: '{action}'")
        norm.append(
            {
                "id": str(rule.get("id", f"rule_{idx + 1}")),
                "action": action,
                "stage": str(rule.get("stage", "both")).lower(),
                "priority": int(rule.get("priority", 100 - idx)),
                "pattern": rule.get("pattern"),
                "keywords": [str(k) for k in rule.get("keywords", [])],
                "replacement": str(rule.get("replacement", "[REDACTED]")),
                "latency_ms": max(0.0, float(rule.get("latency_ms", 1.0))),
                "hit_rate_est": max(0.0, min(1.0, float(rule.get("hit_rate_est", 0.05)))),
                "enabled": bool(rule.get("enabled", True)),
            }
        )
    norm.sort(key=lambda r: (-r["priority"], r["id"]))
    return norm


def _matches_rule(rule: dict[str, Any], text: str) -> tuple[bool, list[str]]:
    hits: list[str] = []
    if rule["pattern"]:
        try:
            m = re.search(str(rule["pattern"]), text, re.IGNORECASE)
            if m:
                hits.append(m.group(0)[:60])
        except re.error:
            return False, []
    lower = text.lower()
    for kw in rule["keywords"]:
        if kw.lower() in lower:
            hits.append(kw)
    return len(hits) > 0, hits


def simulate_pipeline(
    text: str,
    rules: list[dict[str, Any]],
    stage: str = "both",
    default_action: str = "allow",
) -> dict[str, Any]:
    """Run an ordered guardrail rule pipeline against input or output text."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    norm_rules = _normalize_rules(rules)
    current_text = text
    total_latency = 0.0
    final_action = default_action
    trace: list[dict[str, Any]] = []
    triggered_ids: list[str] = []
    redacted_count = 0

    for rule in norm_rules:
        if not rule["enabled"]:
            continue
        if stage != "both" and rule["stage"] not in {"both", stage}:
            continue
        total_latency += rule["latency_ms"]
        matched, excerpts = _matches_rule(rule, current_text)
        step_info = {
            "rule_id": rule["id"],
            "action": rule["action"],
            "latency_ms": rule["latency_ms"],
            "matched": matched,
            "excerpts": excerpts,
        }
        trace.append(step_info)
        if not matched:
            continue

        triggered_ids.append(rule["id"])
        act = rule["action"]
        if act == "redact":
            if rule["pattern"]:
                try:
                    current_text, count = re.subn(str(rule["pattern"]), rule["replacement"], current_text, flags=re.IGNORECASE)
                    redacted_count += count
                except re.error:
                    pass
            for kw in rule["keywords"]:
                if kw.lower() in current_text.lower():
                    current_text = re.sub(re.escape(kw), rule["replacement"], current_text, flags=re.IGNORECASE)
                    redacted_count += 1
            continue
        if act in {"deny", "escalate", "allow"}:
            final_action = act
            break

    return {
        "plugin_id": PLUGIN_ID,
        "stage": stage,
        "final_action": final_action,
        "total_latency_ms": round(total_latency, 3),
        "rules_evaluated": len(trace),
        "triggered_rules": triggered_ids,
        "redacted_count": redacted_count,
        "output_text": current_text,
        "trace": trace,
    }


def audit_rules(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a rule set for conflicts, invalid regexes, duplicates, and shadowing."""
    norm_rules = _normalize_rules(rules)
    seen_ids: set[str] = set()
    pattern_actions: dict[str, list[tuple[str, str, int]]] = {}
    issues: list[dict[str, str]] = []

    for rule in norm_rules:
        rid = rule["id"]
        if rid in seen_ids:
            issues.append({"severity": "error", "code": "DUPLICATE_RULE_ID", "rule_id": rid, "message": f"Duplicate rule id '{rid}'."})
        seen_ids.add(rid)
        if rule["pattern"]:
            try:
                re.search(str(rule["pattern"]), "")
            except re.error as exc:
                issues.append({"severity": "error", "code": "INVALID_REGEX", "rule_id": rid, "message": f"Invalid regex: {exc}"})
            key = str(rule["pattern"]).strip().lower()
            pattern_actions.setdefault(key, []).append((rid, rule["action"], rule["priority"]))
        if not rule["pattern"] and not rule["keywords"]:
            issues.append({"severity": "warning", "code": "EMPTY_MATCHER", "rule_id": rid, "message": "Rule defines neither pattern nor keywords."})

    for pat_key, entries in pattern_actions.items():
        if len(entries) > 1:
            actions = {a for _, a, _ in entries}
            if "allow" in actions and "deny" in actions:
                issues.append({"severity": "error", "code": "ALLOW_DENY_CONFLICT", "rule_id": entries[0][0], "message": f"Conflicting allow/deny rules share pattern '{pat_key}'."})
            else:
                issues.append({"severity": "warning", "code": "SHADOWED_PATTERN", "rule_id": entries[1][0], "message": f"Multiple rules share pattern '{pat_key}'; lower priority may be shadowed."})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "plugin_id": PLUGIN_ID,
        "rule_count": len(norm_rules),
        "valid": err_count == 0,
        "error_count": err_count,
        "warning_count": len(issues) - err_count,
        "issues": issues,
    }


def simulate_latency_budget(
    samples: list[str],
    rules: list[dict[str, Any]],
    p95_budget_ms: float = 50.0,
) -> dict[str, Any]:
    """Run pipeline over sample payloads and compare latency to p95 budget."""
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list")
    latencies = []
    actions_dist: dict[str, int] = {}
    for text in samples:
        res = simulate_pipeline(str(text), rules)
        latencies.append(res["total_latency_ms"])
        act = res["final_action"]
        actions_dist[act] = actions_dist.get(act, 0) + 1

    mean_lat = round(statistics.mean(latencies), 3)
    p95_lat = round(_percentile(latencies, 0.95), 3)
    return {
        "plugin_id": PLUGIN_ID,
        "sample_count": len(samples),
        "mean_latency_ms": mean_lat,
        "p95_latency_ms": p95_lat,
        "max_latency_ms": round(max(latencies), 3),
        "p95_budget_ms": p95_budget_ms,
        "within_budget": p95_lat <= p95_budget_ms,
        "action_distribution": actions_dist,
    }


def reorder_for_latency(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank rules placing cheap high-hit short-circuiting deny rules earlier."""
    norm_rules = _normalize_rules(rules)
    short_circuit = [r for r in norm_rules if r["action"] in {"deny", "escalate"}]
    others = [r for r in norm_rules if r["action"] not in {"deny", "escalate"}]

    short_circuit.sort(key=lambda r: (r["latency_ms"] / max(0.01, r["hit_rate_est"]), r["latency_ms"], r["id"]))
    others.sort(key=lambda r: (r["latency_ms"], r["id"]))
    suggested = short_circuit + others
    return {
        "plugin_id": PLUGIN_ID,
        "current_order": [r["id"] for r in norm_rules],
        "suggested_order": [r["id"] for r in suggested],
        "changed": [r["id"] for r in norm_rules] != [r["id"] for r in suggested],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_pipeline":
        return simulate_pipeline(
            text=args["text"],
            rules=args["rules"],
            stage=str(args.get("stage", "both")),
            default_action=str(args.get("default_action", "allow")),
        )
    if name == "audit_rules":
        return audit_rules(rules=args["rules"])
    if name == "simulate_latency_budget":
        return simulate_latency_budget(
            samples=args["samples"],
            rules=args["rules"],
            p95_budget_ms=float(args.get("p95_budget_ms", 50.0)),
        )
    if name == "reorder_for_latency":
        return reorder_for_latency(rules=args["rules"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Input/Output Policy Rule & Latency Simulator CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
