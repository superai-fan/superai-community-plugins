"""Pure-stdlib DMN-inspired decision table engine with conflict analysis and trace explanation."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rule-decision-table"

_VALID_POLICIES = ("first", "collect", "priority", "unique")
_VALID_OPS = ("eq", "neq", "gt", "gte", "lt", "lte", "in", "between", "regex", "any")
_MISSING = object()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_table",
        "description": "Validate decision table structure, hit policy, operators, regex patterns, and rule IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "object"},
            },
            "required": ["table"],
        },
    },
    {
        "name": "evaluate_record",
        "description": "Evaluate a single record against a decision table under its hit policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "object"},
                "record": {"type": "object"},
            },
            "required": ["table", "record"],
        },
    },
    {
        "name": "evaluate_batch",
        "description": "Evaluate multiple records and return hit frequency distribution and unmatched indices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "object"},
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["table", "records"],
        },
    },
    {
        "name": "analyze_conflicts",
        "description": "Detect unreachable/shadowed rules, duplicates, and conflicting outputs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "object"},
            },
            "required": ["table"],
        },
    },
    {
        "name": "explain_trace",
        "description": "Produce a detailed step-by-step rule firing trace for a single record.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "object"},
                "record": {"type": "object"},
            },
            "required": ["table", "record"],
        },
    },
]


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _get_field(record: dict[str, Any], path: str) -> Any:
    current: Any = record
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return _MISSING
    return current


def _normalize_condition(raw: Any) -> tuple[str, Any]:
    if isinstance(raw, dict):
        if len(raw) == 0:
            return ("any", True)
        if len(raw) > 1:
            raise ValueError(f"Condition object must specify exactly one operator, got {sorted(raw.keys())}")
        op, target = next(iter(raw.items()))
        op_name = str(op).strip().lower()
        if op_name not in _VALID_OPS:
            raise ValueError(f"Unsupported operator: {op_name}")
        return (op_name, target)
    if raw is None or raw == "*":
        return ("any", True)
    return ("eq", raw)


def validate_table(table: dict[str, Any]) -> dict[str, Any]:
    """Validate a decision table definition and return structured errors and warnings."""
    if not isinstance(table, dict):
        raise ValueError("table must be an object")
    errors: list[str] = []
    warnings: list[str] = []

    hit_policy = str(table.get("hit_policy", "first")).strip().lower()
    if hit_policy not in _VALID_POLICIES:
        errors.append(f"hit_policy must be one of {_VALID_POLICIES}, got '{hit_policy}'")

    rules = table.get("rules")
    if not isinstance(rules, list) or not rules:
        errors.append("rules must be a non-empty list")
        rules = []

    seen_ids: set[str] = set()
    all_fields: set[str] = set()
    declared_inputs = table.get("inputs")
    if declared_inputs is not None and not isinstance(declared_inputs, list):
        errors.append("inputs must be a list of field names")
        declared_inputs = None

    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            errors.append(f"rule[{idx}] must be an object")
            continue
        rid = str(rule.get("id") or f"rule_{idx + 1}")
        if rid in seen_ids:
            errors.append(f"duplicate rule id: '{rid}'")
        seen_ids.add(rid)

        when = rule.get("when", {})
        if not isinstance(when, dict):
            errors.append(f"rule '{rid}': 'when' must be an object")
            continue
        if "output" not in rule:
            errors.append(f"rule '{rid}': missing 'output'")
        if hit_policy == "priority" and "priority" not in rule:
            warnings.append(f"rule '{rid}': missing explicit 'priority' under priority hit policy (defaults to 0)")
        if "priority" in rule and not _is_number(rule["priority"]):
            errors.append(f"rule '{rid}': 'priority' must be numeric")

        for field, raw_cond in when.items():
            all_fields.add(field)
            if declared_inputs and field not in declared_inputs:
                warnings.append(f"rule '{rid}': field '{field}' is not listed in table.inputs")
            try:
                op, target = _normalize_condition(raw_cond)
            except ValueError as exc:
                errors.append(f"rule '{rid}', field '{field}': {exc}")
                continue
            if op in ("gt", "gte", "lt", "lte") and not _is_number(target):
                errors.append(f"rule '{rid}', field '{field}': operator '{op}' requires a numeric target")
            elif op == "in" and not isinstance(target, list):
                errors.append(f"rule '{rid}', field '{field}': operator 'in' requires a list target")
            elif op == "between":
                if not isinstance(target, list) or len(target) != 2 or not all(_is_number(x) for x in target):
                    errors.append(f"rule '{rid}', field '{field}': operator 'between' requires [low, high] numbers")
                elif float(target[0]) > float(target[1]):
                    errors.append(f"rule '{rid}', field '{field}': 'between' lower bound exceeds upper bound")
            elif op == "regex":
                if not isinstance(target, str):
                    errors.append(f"rule '{rid}', field '{field}': operator 'regex' requires a string pattern")
                else:
                    try:
                        re.compile(target)
                    except re.error as exc:
                        errors.append(f"rule '{rid}', field '{field}': invalid regex '{target}': {exc}")

    return {
        "valid": len(errors) == 0,
        "hit_policy": hit_policy,
        "rule_count": len(rules),
        "fields": sorted(all_fields),
        "errors": errors,
        "warnings": warnings,
    }


def _match_condition(actual: Any, op: str, target: Any) -> tuple[bool, str]:
    if op == "any":
        return (True, "wildcard matches any value")
    if actual is _MISSING:
        return (False, "field missing from record")
    if op == "eq":
        matched = actual == target
        return (matched, f"{actual!r} == {target!r}" if matched else f"{actual!r} != {target!r}")
    if op == "neq":
        matched = actual != target
        return (matched, f"{actual!r} != {target!r}" if matched else f"{actual!r} == {target!r}")
    if op in ("gt", "gte", "lt", "lte"):
        if not _is_number(actual) or not _is_number(target):
            return (False, f"non-numeric comparison: {actual!r} {op} {target!r}")
        lhs, rhs = float(actual), float(target)
        matched = (
            lhs > rhs if op == "gt"
            else lhs >= rhs if op == "gte"
            else lhs < rhs if op == "lt"
            else lhs <= rhs
        )
        return (matched, f"{lhs} {op} {rhs}")
    if op == "in":
        if not isinstance(target, list):
            return (False, "target for 'in' is not a list")
        matched = actual in target
        return (matched, f"{actual!r} in {target!r}" if matched else f"{actual!r} not in {target!r}")
    if op == "between":
        if not _is_number(actual) or not isinstance(target, list) or len(target) != 2:
            return (False, f"invalid between check: {actual!r} between {target!r}")
        lhs, lo, hi = float(actual), float(target[0]), float(target[1])
        matched = lo <= lhs <= hi
        return (matched, f"{lhs} in [{lo}, {hi}]" if matched else f"{lhs} outside [{lo}, {hi}]")
    if op == "regex":
        if actual is None:
            return (False, "null value cannot match regex")
        matched = re.search(str(target), str(actual)) is not None
        return (matched, f"{str(actual)!r} matched /{target}/" if matched else f"{str(actual)!r} did not match /{target}/")
    return (False, f"unsupported operator '{op}'")


def _check_rule(rule: dict[str, Any], idx: int, record: dict[str, Any]) -> tuple[bool, list[dict[str, Any]]]:
    when = rule.get("when", {})
    checks: list[dict[str, Any]] = []
    all_matched = True
    for field, raw_cond in when.items():
        op, target = _normalize_condition(raw_cond)
        actual = _get_field(record, field)
        matched, detail = _match_condition(actual, op, target)
        checks.append({
            "field": field,
            "operator": op,
            "expected": target,
            "actual": None if actual is _MISSING else actual,
            "missing": actual is _MISSING,
            "matched": matched,
            "reason": detail,
        })
        if not matched:
            all_matched = False
    return (all_matched, checks)


def evaluate_record(table: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one record against a validated decision table."""
    if not isinstance(record, dict):
        raise ValueError("record must be an object")
    validation = validate_table(table)
    if not validation["valid"]:
        raise ValueError("Invalid decision table: " + "; ".join(validation["errors"]))

    hit_policy = validation["hit_policy"]
    rules: list[dict[str, Any]] = table["rules"]
    matched_rules: list[dict[str, Any]] = []

    for idx, rule in enumerate(rules):
        rid = str(rule.get("id") or f"rule_{idx + 1}")
        matched, _ = _check_rule(rule, idx, record)
        if matched:
            matched_rules.append({
                "id": rid,
                "index": idx,
                "priority": float(rule.get("priority", 0)),
                "output": rule.get("output"),
            })
            if hit_policy == "first":
                break

    policy_violation: str | None = None
    default_output = table.get("default_output")
    used_default = False

    if not matched_rules:
        output = default_output
        used_default = "default_output" in table
        selected_ids: list[str] = []
    elif hit_policy == "first":
        output = matched_rules[0]["output"]
        selected_ids = [matched_rules[0]["id"]]
    elif hit_policy == "collect":
        output = [m["output"] for m in matched_rules]
        selected_ids = [m["id"] for m in matched_rules]
    elif hit_policy == "priority":
        ordered = sorted(matched_rules, key=lambda m: (-m["priority"], m["index"]))
        output = ordered[0]["output"]
        selected_ids = [ordered[0]["id"]]
    else:
        if len(matched_rules) > 1:
            policy_violation = f"unique hit policy violated by rules: {[m['id'] for m in matched_rules]}"
        output = matched_rules[0]["output"]
        selected_ids = [matched_rules[0]["id"]]

    return {
        "hit_policy": hit_policy,
        "matched": len(matched_rules) > 0,
        "matched_rule_ids": [m["id"] for m in matched_rules],
        "selected_rule_ids": selected_ids,
        "used_default": used_default,
        "output": output,
        "policy_violation": policy_violation,
    }


def evaluate_batch(table: dict[str, Any], records: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate a batch of records and aggregate hit statistics."""
    if not isinstance(records, list):
        raise ValueError("records must be a list of objects")
    results: list[dict[str, Any]] = []
    hit_counts: dict[str, int] = {}
    unmatched_indices: list[int] = []
    violations = 0

    for idx, rec in enumerate(records):
        res = evaluate_record(table, rec)
        results.append({"index": idx, **res})
        if not res["matched"]:
            unmatched_indices.append(idx)
        if res["policy_violation"]:
            violations += 1
        for rid in res["selected_rule_ids"]:
            hit_counts[rid] = hit_counts.get(rid, 0) + 1

    return {
        "total_records": len(records),
        "matched_records": len(records) - len(unmatched_indices),
        "unmatched_indices": unmatched_indices,
        "violation_count": violations,
        "rule_hit_counts": hit_counts,
        "results": results,
    }


def _numeric_interval(op: str, target: Any) -> tuple[float, float, bool, bool] | None:
    if op == "eq" and _is_number(target):
        v = float(target)
        return (v, v, True, True)
    if op == "gt" and _is_number(target):
        return (float(target), math.inf, False, False)
    if op == "gte" and _is_number(target):
        return (float(target), math.inf, True, False)
    if op == "lt" and _is_number(target):
        return (-math.inf, float(target), False, False)
    if op == "lte" and _is_number(target):
        return (-math.inf, float(target), False, True)
    if op == "between" and isinstance(target, list) and len(target) == 2 and all(_is_number(x) for x in target):
        return (float(target[0]), float(target[1]), True, True)
    return None


def _intervals_overlap(a: tuple[float, float, bool, bool], b: tuple[float, float, bool, bool]) -> bool:
    a_lo, a_hi, a_lo_inc, a_hi_inc = a
    b_lo, b_hi, b_lo_inc, b_hi_inc = b
    if a_hi < b_lo or (a_hi == b_lo and not (a_hi_inc and b_lo_inc)):
        return False
    if b_hi < a_lo or (b_hi == a_lo and not (b_hi_inc and a_lo_inc)):
        return False
    return True


def _interval_subsumes(a: tuple[float, float, bool, bool], b: tuple[float, float, bool, bool]) -> bool:
    a_lo, a_hi, a_lo_inc, a_hi_inc = a
    b_lo, b_hi, b_lo_inc, b_hi_inc = b
    lo_ok = a_lo < b_lo or (a_lo == b_lo and (a_lo_inc or not b_lo_inc))
    hi_ok = a_hi > b_hi or (a_hi == b_hi and (a_hi_inc or not b_hi_inc))
    return lo_ok and hi_ok


def _cond_subsumes(a: tuple[str, Any], b: tuple[str, Any]) -> bool:
    op_a, tgt_a = a
    op_b, tgt_b = b
    if op_a == "any":
        return True
    if op_b == "any":
        return False
    if (op_a, tgt_a) == (op_b, tgt_b):
        return True
    iv_a = _numeric_interval(op_a, tgt_a)
    iv_b = _numeric_interval(op_b, tgt_b)
    if iv_a and iv_b:
        return _interval_subsumes(iv_a, iv_b)
    if op_a == "in" and isinstance(tgt_a, list):
        if op_b == "eq":
            return tgt_b in tgt_a
        if op_b == "in" and isinstance(tgt_b, list):
            return all(item in tgt_a for item in tgt_b)
    if op_a == "neq" and op_b == "eq":
        return tgt_b != tgt_a
    if op_a == "neq" and op_b == "in" and isinstance(tgt_b, list):
        return tgt_a not in tgt_b
    return False


def _cond_overlaps(a: tuple[str, Any], b: tuple[str, Any]) -> bool:
    op_a, tgt_a = a
    op_b, tgt_b = b
    if op_a == "any" or op_b == "any":
        return True
    if (op_a, tgt_a) == (op_b, tgt_b):
        return True
    iv_a = _numeric_interval(op_a, tgt_a)
    iv_b = _numeric_interval(op_b, tgt_b)
    if iv_a and iv_b:
        return _intervals_overlap(iv_a, iv_b)
    if op_a == "eq" and op_b == "eq":
        return tgt_a == tgt_b
    if op_a == "neq" and op_b == "eq":
        return tgt_a != tgt_b
    if op_a == "eq" and op_b == "neq":
        return tgt_a != tgt_b
    if op_a == "in" and op_b == "eq":
        return isinstance(tgt_a, list) and tgt_b in tgt_a
    if op_a == "eq" and op_b == "in":
        return isinstance(tgt_b, list) and tgt_a in tgt_b
    if op_a == "in" and op_b == "in":
        return isinstance(tgt_a, list) and isinstance(tgt_b, list) and any(x in tgt_b for x in tgt_a)
    if op_a == "regex" and op_b == "eq":
        return isinstance(tgt_a, str) and re.search(tgt_a, str(tgt_b)) is not None
    if op_a == "eq" and op_b == "regex":
        return isinstance(tgt_b, str) and re.search(tgt_b, str(tgt_a)) is not None
    # Conservative default for incomparable operators (e.g., two regexes).
    return True


def _rule_cond_map(rule: dict[str, Any]) -> dict[str, tuple[str, Any]]:
    when = rule.get("when", {})
    return {field: _normalize_condition(raw) for field, raw in when.items()}


def analyze_conflicts(table: dict[str, Any]) -> dict[str, Any]:
    """Statically detect duplicate, shadowed/unreachable, and conflicting rules."""
    validation = validate_table(table)
    if not validation["valid"]:
        raise ValueError("Invalid decision table: " + "; ".join(validation["errors"]))

    hit_policy = validation["hit_policy"]
    rules: list[dict[str, Any]] = table["rules"]
    cond_maps = [_rule_cond_map(r) for r in rules]
    rule_ids = [str(r.get("id") or f"rule_{i + 1}") for i, r in enumerate(rules)]

    duplicates: list[dict[str, str]] = []
    shadowed: list[dict[str, str]] = []
    conflicts: list[dict[str, Any]] = []
    unique_overlaps: list[dict[str, str]] = []

    for i in range(len(rules)):
        for j in range(i + 1, len(rules)):
            fields = set(cond_maps[i].keys()) | set(cond_maps[j].keys())
            ci_sub_cj = all(
                _cond_subsumes(cond_maps[i].get(f, ("any", True)), cond_maps[j].get(f, ("any", True)))
                for f in fields
            )
            cj_sub_ci = all(
                _cond_subsumes(cond_maps[j].get(f, ("any", True)), cond_maps[i].get(f, ("any", True)))
                for f in fields
            )
            overlaps = all(
                _cond_overlaps(cond_maps[i].get(f, ("any", True)), cond_maps[j].get(f, ("any", True)))
                for f in fields
            )

            same_output = rules[i].get("output") == rules[j].get("output")
            if ci_sub_cj and cj_sub_ci:
                duplicates.append({"rule_a": rule_ids[i], "rule_b": rule_ids[j]})
            if ci_sub_cj and hit_policy == "first":
                shadowed.append({
                    "shadowed_rule": rule_ids[j],
                    "by_rule": rule_ids[i],
                    "reason": "earlier rule subsumes all conditions under first hit policy",
                })
            if overlaps and not same_output:
                conflicts.append({
                    "rule_a": rule_ids[i],
                    "rule_b": rule_ids[j],
                    "output_a": rules[i].get("output"),
                    "output_b": rules[j].get("output"),
                })
            if overlaps and hit_policy == "unique":
                unique_overlaps.append({"rule_a": rule_ids[i], "rule_b": rule_ids[j]})

    has_issues = bool(duplicates or shadowed or conflicts or unique_overlaps)
    return {
        "hit_policy": hit_policy,
        "rule_count": len(rules),
        "clean": not has_issues,
        "duplicates": duplicates,
        "shadowed_rules": shadowed,
        "conflicting_rules": conflicts,
        "unique_overlaps": unique_overlaps,
    }


def explain_trace(table: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    """Generate a step-by-step evaluation trace for a single record."""
    if not isinstance(record, dict):
        raise ValueError("record must be an object")
    validation = validate_table(table)
    if not validation["valid"]:
        raise ValueError("Invalid decision table: " + "; ".join(validation["errors"]))

    hit_policy = validation["hit_policy"]
    rules: list[dict[str, Any]] = table["rules"]
    steps: list[dict[str, Any]] = []
    short_circuited_at: str | None = None

    for idx, rule in enumerate(rules):
        rid = str(rule.get("id") or f"rule_{idx + 1}")
        if short_circuited_at is not None:
            steps.append({
                "rule_id": rid,
                "index": idx,
                "status": "skipped",
                "reason": f"short-circuited after '{short_circuited_at}' under first hit policy",
                "conditions": [],
            })
            continue
        matched, checks = _check_rule(rule, idx, record)
        steps.append({
            "rule_id": rid,
            "index": idx,
            "status": "matched" if matched else "missed",
            "output": rule.get("output") if matched else None,
            "conditions": checks,
        })
        if matched and hit_policy == "first":
            short_circuited_at = rid

    decision = evaluate_record(table, record)
    return {
        "hit_policy": hit_policy,
        "short_circuited_at": short_circuited_at,
        "decision": decision,
        "trace": steps,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_table":
            result = validate_table(args["table"])
        elif tool_name == "evaluate_record":
            result = evaluate_record(args["table"], args["record"])
        elif tool_name == "evaluate_batch":
            result = evaluate_batch(args["table"], args["records"])
        elif tool_name == "analyze_conflicts":
            result = analyze_conflicts(args["table"])
        elif tool_name == "explain_trace":
            result = explain_trace(args["table"], args["record"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="DMN-inspired decision table engine")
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
