"""Pure-stdlib offline agent tool-dispatch dry-run harness."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-agent-tool-sandbox"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "replay_sandbox",
        "description": "Replay tool calls against mock fixtures and evaluate call-order, arg invariants, and step budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
                "fixtures": {"type": "array", "items": {"type": "object"}},
                "assertions": {"type": "object"},
                "strict_fixtures": {"type": "boolean"},
            },
            "required": ["calls", "fixtures"],
        },
    },
    {
        "name": "check_invariants",
        "description": "Evaluate sequence, precedence, forbidden-tool, budget, and arg invariants on a call trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
                "assertions": {"type": "object"},
            },
            "required": ["calls", "assertions"],
        },
    },
    {
        "name": "validate_fixtures",
        "description": "Validate mock fixture definitions for structure, duplicates, and conflicting matchers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fixtures": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["fixtures"],
        },
    },
    {
        "name": "diff_traces",
        "description": "Compare baseline vs candidate tool-call traces for sequence and argument drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array", "items": {"type": "object"}},
                "candidate": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["baseline", "candidate"],
        },
    },
]


def _args_subset_match(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    for k, v in expected.items():
        if k not in actual or actual[k] != v:
            return False
    return True


def _match_fixture(call: dict[str, Any], fixtures: list[dict[str, Any]], used_counts: dict[int, int]) -> tuple[int | None, dict[str, Any] | None]:
    tool = str(call.get("tool", call.get("name", "")))
    args = call.get("args", {}) if isinstance(call.get("args"), dict) else {}
    best_idx: int | None = None
    best_specificity = -1

    for idx, fx in enumerate(fixtures):
        if not isinstance(fx, dict):
            continue
        if str(fx.get("tool", "")) != tool:
            continue
        max_uses = fx.get("max_uses")
        if max_uses is not None and used_counts.get(idx, 0) >= int(max_uses):
            continue
        matcher = fx.get("match_args")
        if isinstance(matcher, dict):
            if not _args_subset_match(matcher, args):
                continue
            spec = len(matcher)
        else:
            spec = 0
        if spec > best_specificity:
            best_specificity = spec
            best_idx = idx
    return (best_idx, fixtures[best_idx]) if best_idx is not None else (None, None)


def validate_fixtures(fixtures: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate mock fixture entries for missing fields and conflicting matchers."""
    if not isinstance(fixtures, list):
        raise ValueError("fixtures must be a list of objects")
    issues: list[dict[str, str]] = []
    seen_sigs: set[str] = set()

    for idx, fx in enumerate(fixtures):
        if not isinstance(fx, dict):
            issues.append({"severity": "error", "code": "invalid_fixture", "message": f"fixture[{idx}] must be an object."})
            continue
        tool = str(fx.get("tool", "")).strip()
        if not tool:
            issues.append({"severity": "error", "code": "missing_tool", "message": f"fixture[{idx}] missing 'tool'."})
            continue
        if "response" not in fx and "error" not in fx:
            issues.append({"severity": "warning", "code": "empty_outcome", "message": f"fixture[{idx}] for '{tool}' defines neither 'response' nor 'error'."})
        matcher = fx.get("match_args", {})
        sig = json.dumps({"tool": tool, "match_args": matcher}, sort_keys=True, ensure_ascii=False)
        if sig in seen_sigs:
            issues.append({"severity": "warning", "code": "duplicate_matcher", "message": f"Duplicate matcher for tool '{tool}' at fixture[{idx}]."})
        seen_sigs.add(sig)

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "fixture_count": len(fixtures),
        "issue_count": len(issues),
        "issues": issues,
    }


def check_invariants(calls: list[dict[str, Any]], assertions: dict[str, Any]) -> dict[str, Any]:
    """Evaluate sequence, ordering, forbidden-tool, budget, and arg assertions."""
    if not isinstance(calls, list):
        raise ValueError("calls must be a list")
    if not isinstance(assertions, dict):
        raise ValueError("assertions must be an object")

    names = [str(c.get("tool", c.get("name", ""))) for c in calls if isinstance(c, dict)]
    counts = Counter(names)
    failures: list[dict[str, str]] = []

    max_steps = assertions.get("max_steps")
    if max_steps is not None and len(names) > int(max_steps):
        failures.append({"code": "step_budget_exceeded", "message": f"Call count {len(names)} exceeds max_steps {max_steps}."})

    for forb in assertions.get("forbidden_tools", []):
        if str(forb) in counts:
            failures.append({"code": "forbidden_tool_called", "message": f"Forbidden tool '{forb}' was invoked {counts[str(forb)]} time(s)."})

    for req in assertions.get("required_tools", []):
        if str(req) not in counts:
            failures.append({"code": "required_tool_missing", "message": f"Required tool '{req}' was never called."})

    expected_seq = assertions.get("expected_sequence")
    if isinstance(expected_seq, list):
        exp = [str(x) for x in expected_seq]
        if names != exp:
            failures.append({"code": "sequence_mismatch", "message": f"Expected sequence {exp}, got {names}."})

    for rule in assertions.get("must_precede", []):
        if isinstance(rule, list) and len(rule) == 2:
            first, second = str(rule[0]), str(rule[1])
            if first in names and second in names and names.index(first) > names.index(second):
                failures.append({"code": "order_violation", "message": f"'{first}' must precede '{second}'."})

    max_per_tool = assertions.get("max_calls_per_tool", {})
    if isinstance(max_per_tool, dict):
        for tname, cap in max_per_tool.items():
            if counts[str(tname)] > int(cap):
                failures.append({"code": "tool_call_cap_exceeded", "message": f"'{tname}' called {counts[str(tname)]} times (cap {cap})."})

    arg_invariants = assertions.get("arg_invariants", [])
    if isinstance(arg_invariants, list):
        for inv in arg_invariants:
            if not isinstance(inv, dict):
                continue
            target_tool = str(inv.get("tool", ""))
            field = str(inv.get("field", ""))
            op = str(inv.get("op", "exists"))
            expected = inv.get("value")
            for idx, call in enumerate(calls):
                if str(call.get("tool", call.get("name", ""))) != target_tool:
                    continue
                args = call.get("args", {}) if isinstance(call.get("args"), dict) else {}
                if op == "exists" and field not in args:
                    failures.append({"code": "arg_invariant_failed", "message": f"call[{idx}] {target_tool}: missing field '{field}'."})
                elif op == "equals" and args.get(field) != expected:
                    failures.append({"code": "arg_invariant_failed", "message": f"call[{idx}] {target_tool}.{field} != {expected!r}."})
                elif op == "in_enum" and isinstance(expected, list) and args.get(field) not in expected:
                    failures.append({"code": "arg_invariant_failed", "message": f"call[{idx}] {target_tool}.{field} not in {expected!r}."})
                elif op == "not_contains" and field in args and str(expected) in str(args[field]):
                    failures.append({"code": "arg_invariant_failed", "message": f"call[{idx}] {target_tool}.{field} contains forbidden text '{expected}'."})
                elif op == "max_val" and field in args and float(args[field]) > float(expected):
                    failures.append({"code": "arg_invariant_failed", "message": f"call[{idx}] {target_tool}.{field} > {expected}."})
                elif op == "min_val" and field in args and float(args[field]) < float(expected):
                    failures.append({"code": "arg_invariant_failed", "message": f"call[{idx}] {target_tool}.{field} < {expected}."})

    return {
        "passed": len(failures) == 0,
        "call_count": len(names),
        "failure_count": len(failures),
        "failures": failures,
    }


def replay_sandbox(
    calls: list[dict[str, Any]],
    fixtures: list[dict[str, Any]],
    assertions: dict[str, Any] | None = None,
    strict_fixtures: bool = True,
) -> dict[str, Any]:
    """Replay tool calls against mock fixtures and evaluate assertions."""
    if not isinstance(calls, list):
        raise ValueError("calls must be a list")
    if not isinstance(fixtures, list):
        raise ValueError("fixtures must be a list")

    used_counts: dict[int, int] = {}
    transcript: list[dict[str, Any]] = []
    unmatched_count = 0
    error_count = 0
    total_latency_ms = 0.0

    for idx, call in enumerate(calls):
        if not isinstance(call, dict):
            raise ValueError(f"call[{idx}] must be an object")
        tool = str(call.get("tool", call.get("name", ""))).strip()
        args = call.get("args", {}) if isinstance(call.get("args"), dict) else {}
        fx_idx, fx = _match_fixture(call, fixtures, used_counts)

        if fx is None or fx_idx is None:
            unmatched_count += 1
            transcript.append({"step": idx, "tool": tool, "args": args, "matched_fixture": None, "ok": False, "error": "no_matching_fixture"})
            continue

        used_counts[fx_idx] = used_counts.get(fx_idx, 0) + 1
        lat = max(0.0, float(fx.get("latency_ms", 0.0)))
        total_latency_ms += lat
        if "error" in fx and fx["error"] is not None:
            error_count += 1
            transcript.append({"step": idx, "tool": tool, "args": args, "matched_fixture": fx_idx, "ok": False, "error": copy.deepcopy(fx["error"]), "latency_ms": lat})
        else:
            transcript.append({"step": idx, "tool": tool, "args": args, "matched_fixture": fx_idx, "ok": True, "response": copy.deepcopy(fx.get("response")), "latency_ms": lat})

    inv_result = check_invariants(calls, assertions) if isinstance(assertions, dict) else {"passed": True, "failure_count": 0, "failures": []}
    fixture_ok = (unmatched_count == 0) if strict_fixtures else True
    return {
        "passed": fixture_ok and inv_result["passed"],
        "call_count": len(calls),
        "unmatched_count": unmatched_count,
        "simulated_error_count": error_count,
        "simulated_total_latency_ms": round(total_latency_ms, 2),
        "invariants": inv_result,
        "transcript": transcript,
    }


def diff_traces(baseline: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare two tool-call traces for sequence and argument drift."""
    if not isinstance(baseline, list) or not isinstance(candidate, list):
        raise ValueError("baseline and candidate must be lists")
    b_tools = [str(c.get("tool", c.get("name", ""))) for c in baseline if isinstance(c, dict)]
    c_tools = [str(c.get("tool", c.get("name", ""))) for c in candidate if isinstance(c, dict)]
    arg_diffs: list[dict[str, Any]] = []
    for idx in range(min(len(baseline), len(candidate))):
        if b_tools[idx] == c_tools[idx]:
            ba = baseline[idx].get("args", {})
            ca = candidate[idx].get("args", {})
            if ba != ca:
                arg_diffs.append({"step": idx, "tool": b_tools[idx], "baseline_args": ba, "candidate_args": ca})

    return {
        "identical": b_tools == c_tools and not arg_diffs,
        "baseline_len": len(b_tools),
        "candidate_len": len(c_tools),
        "sequence_changed": b_tools != c_tools,
        "baseline_sequence": b_tools,
        "candidate_sequence": c_tools,
        "arg_diffs": arg_diffs,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "replay_sandbox":
            result = replay_sandbox(
                calls=args["calls"],
                fixtures=args["fixtures"],
                assertions=args.get("assertions"),
                strict_fixtures=bool(args.get("strict_fixtures", True)),
            )
        elif tool_name == "check_invariants":
            result = check_invariants(args["calls"], args["assertions"])
        elif tool_name == "validate_fixtures":
            result = validate_fixtures(args["fixtures"])
        elif tool_name == "diff_traces":
            result = diff_traces(args["baseline"], args["candidate"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline agent tool-dispatch sandbox")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
