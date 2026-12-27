"""Deterministic offline MCP tool mock runner with argument matching, fault injection, and fixture coverage."""

from __future__ import annotations

import argparse
from collections import Counter
import copy
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-tool-mock"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_calls",
        "description": "Replay tool calls against declarative fixtures with match rules, sequences, latency, and error injection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fixtures": {"type": "array", "items": {"type": "object"}},
                "calls": {"type": "array", "items": {"type": "object"}},
                "strict_unmatched": {"type": "boolean", "default": False},
            },
            "required": ["fixtures", "calls"],
        },
    },
    {
        "name": "validate_fixtures",
        "description": "Audit mock fixture definitions for duplicate IDs, missing fields, and shadowed default rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fixtures": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["fixtures"],
        },
    },
    {
        "name": "assert_expectations",
        "description": "Assert expected call counts, error limits, and matched fixtures on a simulation trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "simulation": {"type": "object"},
                "expectations": {"type": "object"},
            },
            "required": ["simulation", "expectations"],
        },
    },
    {
        "name": "coverage_report",
        "description": "Compute fixture rule hit counts and identify unused mock fixtures from a simulation result.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fixtures": {"type": "array", "items": {"type": "object"}},
                "simulation": {"type": "object"},
            },
            "required": ["fixtures", "simulation"],
        },
    },
]


def _matches_args(match_spec: Any, actual_args: dict[str, Any]) -> bool:
    if not match_spec:
        return True
    if not isinstance(match_spec, dict):
        return False
    for key, expected in match_spec.items():
        if key not in actual_args:
            return False
        actual = actual_args[key]
        if isinstance(expected, dict) and "$op" in expected:
            op = expected["$op"]
            target = expected.get("value")
            if op == "eq" and actual != target:
                return False
            if op == "contains" and (not isinstance(actual, (str, list)) or target not in actual):
                return False
            if op == "in" and (not isinstance(target, (list, tuple, set)) or actual not in target):
                return False
            if op == "gt" and (not isinstance(actual, (int, float)) or not isinstance(target, (int, float)) or actual <= target):
                return False
        elif actual != expected:
            return False
    return True


def validate_fixtures(fixtures: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate declarative mock fixture definitions."""
    if not isinstance(fixtures, list) or not fixtures:
        raise ValueError("fixtures must be a non-empty list")
    seen_ids: set[str] = set()
    default_seen_for_tool: set[str] = set()
    issues: list[dict[str, str]] = []

    for idx, fx in enumerate(fixtures):
        fid = str(fx.get("id", f"fx_{idx + 1}"))
        tool = str(fx.get("tool", "")).strip()
        if fid in seen_ids:
            issues.append({"severity": "error", "code": "DUPLICATE_FIXTURE_ID", "fixture": fid, "message": f"Duplicate fixture id '{fid}'."})
        seen_ids.add(fid)
        if not tool:
            issues.append({"severity": "error", "code": "MISSING_TOOL_NAME", "fixture": fid, "message": "Fixture omits 'tool' name."})
            continue
        has_response = "response" in fx or "responses" in fx or "error" in fx
        if not has_response:
            issues.append({"severity": "error", "code": "MISSING_OUTCOME", "fixture": fid, "message": "Fixture must define response, responses, or error."})
        if not fx.get("match"):
            if tool in default_seen_for_tool:
                issues.append({"severity": "warning", "code": "SHADOWED_DEFAULT", "fixture": fid, "message": f"Multiple catch-all fixtures defined for '{tool}'."})
            default_seen_for_tool.add(tool)
        if "responses" in fx and (not isinstance(fx["responses"], list) or not fx["responses"]):
            issues.append({"severity": "error", "code": "EMPTY_SEQUENCE", "fixture": fid, "message": "'responses' must be a non-empty list."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "plugin_id": PLUGIN_ID,
        "fixture_count": len(fixtures),
        "valid": errors == 0,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def simulate_calls(
    fixtures: list[dict[str, Any]],
    calls: list[dict[str, Any]],
    strict_unmatched: bool = False,
) -> dict[str, Any]:
    """Deterministically execute calls against mock fixtures with fault injection."""
    if not isinstance(fixtures, list) or not fixtures:
        raise ValueError("fixtures must be a non-empty list")
    if not isinstance(calls, list):
        raise ValueError("calls must be a list")

    norm_fx = []
    for idx, fx in enumerate(fixtures):
        entry = copy.deepcopy(fx)
        entry.setdefault("id", f"fx_{idx + 1}")
        entry.setdefault("latency_ms", 0)
        entry.setdefault("priority", 0)
        norm_fx.append(entry)
    norm_fx.sort(key=lambda f: (-int(f["priority"]), 0 if f.get("match") else 1, str(f["id"])))

    fx_counters: Counter[str] = Counter()
    tool_counters: Counter[str] = Counter()
    trace: list[dict[str, Any]] = []
    total_latency = 0
    error_count = 0
    unmatched_count = 0

    for step_idx, call in enumerate(calls, start=1):
        tool = str(call.get("tool", ""))
        args = call.get("args", {})
        if not isinstance(args, dict):
            args = {}
        tool_counters[tool] += 1

        matched_fx = None
        for fx in norm_fx:
            if fx.get("tool") == tool and _matches_args(fx.get("match"), args):
                matched_fx = fx
                break

        if matched_fx is None:
            unmatched_count += 1
            error_count += 1
            record = {
                "step": step_idx,
                "tool": tool,
                "matched_fixture": None,
                "status": "unmatched",
                "latency_ms": 0,
                "error": f"No mock fixture matched tool '{tool}'",
                "response": None,
            }
            trace.append(record)
            if strict_unmatched:
                raise ValueError(f"Unmatched call at step {step_idx} for tool '{tool}'")
            continue

        fid = str(matched_fx["id"])
        call_num = fx_counters[fid] + 1
        fx_counters[fid] = call_num
        lat = max(0, int(matched_fx.get("latency_ms", 0)))
        total_latency += lat

        fail_on = set(int(x) for x in matched_fx.get("fail_on_calls", []))
        if call_num in fail_on or matched_fx.get("error"):
            err_msg = str(matched_fx.get("error", f"Injected fault on call #{call_num}"))
            error_count += 1
            trace.append(
                {
                    "step": step_idx,
                    "tool": tool,
                    "matched_fixture": fid,
                    "fixture_call_number": call_num,
                    "status": "error",
                    "latency_ms": lat,
                    "error": err_msg,
                    "response": None,
                }
            )
            continue

        if isinstance(matched_fx.get("responses"), list) and matched_fx["responses"]:
            seq = matched_fx["responses"]
            resp = copy.deepcopy(seq[min(call_num - 1, len(seq) - 1)])
        else:
            resp = copy.deepcopy(matched_fx.get("response"))

        trace.append(
            {
                "step": step_idx,
                "tool": tool,
                "matched_fixture": fid,
                "fixture_call_number": call_num,
                "status": "ok",
                "latency_ms": lat,
                "error": None,
                "response": resp,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "call_count": len(calls),
        "error_count": error_count,
        "unmatched_count": unmatched_count,
        "total_latency_ms": total_latency,
        "fixture_hits": dict(fx_counters),
        "tool_counts": dict(tool_counters),
        "trace": trace,
    }


def assert_expectations(simulation: dict[str, Any], expectations: dict[str, Any]) -> dict[str, Any]:
    """Verify assertions against a simulation result."""
    if not isinstance(simulation, dict) or not isinstance(expectations, dict):
        raise ValueError("simulation and expectations must be objects")
    failures: list[str] = []
    tool_counts = simulation.get("tool_counts", {})

    if "max_errors" in expectations and int(simulation.get("error_count", 0)) > int(expectations["max_errors"]):
        failures.append(f"error_count {simulation.get('error_count')} exceeds max_errors {expectations['max_errors']}")
    if "max_unmatched" in expectations and int(simulation.get("unmatched_count", 0)) > int(expectations["max_unmatched"]):
        failures.append(f"unmatched_count {simulation.get('unmatched_count')} exceeds max_unmatched {expectations['max_unmatched']}")
    for tool_name, expected_cnt in expectations.get("expected_tool_counts", {}).items():
        actual = int(tool_counts.get(tool_name, 0))
        if actual != int(expected_cnt):
            failures.append(f"tool '{tool_name}' called {actual}x, expected {expected_cnt}x")
    for fid in expectations.get("must_hit_fixtures", []):
        if simulation.get("fixture_hits", {}).get(fid, 0) < 1:
            failures.append(f"expected fixture '{fid}' was never hit")

    return {"plugin_id": PLUGIN_ID, "passed": len(failures) == 0, "failure_count": len(failures), "failures": failures}


def coverage_report(fixtures: list[dict[str, Any]], simulation: dict[str, Any]) -> dict[str, Any]:
    """Report hit counts and unused fixtures from a simulation run."""
    all_ids = [str(fx.get("id", f"fx_{i + 1}")) for i, fx in enumerate(fixtures)]
    hits = simulation.get("fixture_hits", {})
    covered = [fid for fid in all_ids if hits.get(fid, 0) > 0]
    unused = [fid for fid in all_ids if hits.get(fid, 0) == 0]
    ratio = round(len(covered) / len(all_ids), 4) if all_ids else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "total_fixtures": len(all_ids),
        "covered_count": len(covered),
        "unused_fixture_ids": unused,
        "coverage_ratio": ratio,
        "hit_counts": {fid: int(hits.get(fid, 0)) for fid in all_ids},
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_calls":
        return simulate_calls(
            fixtures=args["fixtures"],
            calls=args["calls"],
            strict_unmatched=bool(args.get("strict_unmatched", False)),
        )
    if name == "validate_fixtures":
        return validate_fixtures(fixtures=args["fixtures"])
    if name == "assert_expectations":
        return assert_expectations(simulation=args["simulation"], expectations=args["expectations"])
    if name == "coverage_report":
        return coverage_report(fixtures=args["fixtures"], simulation=args["simulation"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Deterministic Offline MCP Tool Mock Server CLI")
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
