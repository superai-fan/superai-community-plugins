"""Pure-stdlib Great-Expectations-style tabular data-quality suite evaluator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-etl-dq-expect"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_suite",
        "description": "Evaluate tabular data-quality expectations over a list of row dicts.",
        "input_schema": {
            "type": "object",
            "required": ["rows", "expectations"],
            "properties": {
                "rows": {"type": "array"},
                "expectations": {"type": "array"},
                "sample_limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "profile_dataset",
        "description": "Profile per-column null rates, uniqueness, types, and numeric ranges.",
        "input_schema": {
            "type": "object",
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array"},
            },
        },
    },
    {
        "name": "check_freshness",
        "description": "Verify dataset timestamp freshness against a maximum allowed age.",
        "input_schema": {
            "type": "object",
            "required": ["rows", "timestamp_column", "now_ts", "max_age_sec"],
            "properties": {
                "rows": {"type": "array"},
                "timestamp_column": {"type": "string"},
                "now_ts": {"type": "number"},
                "max_age_sec": {"type": "number"},
            },
        },
    },
    {
        "name": "score_quality_gate",
        "description": "Evaluate expectations and compute a weighted pass/warn/fail scorecard.",
        "input_schema": {
            "type": "object",
            "required": ["rows", "expectations"],
            "properties": {
                "rows": {"type": "array"},
                "expectations": {"type": "array"},
                "pass_threshold": {"type": "number"},
                "warn_threshold": {"type": "number"},
            },
        },
    },
    {
        "name": "lint_expectation_suite",
        "description": "Audit an expectation suite for duplicates, conflicts, and coverage gaps.",
        "input_schema": {
            "type": "object",
            "required": ["expectations"],
            "properties": {
                "expectations": {"type": "array"},
                "required_columns": {"type": "array"},
            },
        },
    },
]

_KNOWN_TYPES = {
    "column_exists",
    "min_row_count",
    "max_row_count",
    "not_null",
    "max_null_rate",
    "unique",
    "between",
    "in_set",
    "regex_match",
    "freshness_max_age_sec",
}


def _validate_rows(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise ValueError("rows must be a list of objects")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(rows):
        if not isinstance(raw, dict):
            raise ValueError(f"rows[{idx}] must be an object")
        out.append(raw)
    return out


def _is_null(val: Any) -> bool:
    return val is None or val == ""


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _eval_one_expectation(
    rows: list[dict[str, Any]],
    exp: dict[str, Any],
    sample_limit: int,
) -> dict[str, Any]:
    rule_type = str(exp.get("type", "")).strip()
    if rule_type not in _KNOWN_TYPES:
        raise ValueError(f"unsupported expectation type: {rule_type}")
    col = str(exp.get("column", ""))
    weight = max(0.1, float(exp.get("weight", 1.0)))
    severity = str(exp.get("severity", "medium")).lower()
    row_count = len(rows)
    failures: list[dict[str, Any]] = []
    ok = True
    observed: Any = None

    if rule_type == "min_row_count":
        threshold = int(exp.get("value", 1))
        ok = row_count >= threshold
        observed = row_count
    elif rule_type == "max_row_count":
        threshold = int(exp.get("value", 1000000))
        ok = row_count <= threshold
        observed = row_count
    elif rule_type == "column_exists":
        if not col:
            raise ValueError("column_exists requires column")
        present = any(col in r for r in rows) if rows else False
        ok = present
        observed = present
    elif rule_type == "not_null":
        if not col:
            raise ValueError("not_null requires column")
        for idx, r in enumerate(rows):
            if _is_null(r.get(col)):
                failures.append({"row": idx, "value": r.get(col)})
        ok = len(failures) == 0
        observed = len(failures)
    elif rule_type == "max_null_rate":
        if not col:
            raise ValueError("max_null_rate requires column")
        max_rate = float(exp.get("max_rate", 0.05))
        nulls = sum(1 for r in rows if _is_null(r.get(col)))
        rate = nulls / row_count if row_count else 0.0
        ok = rate <= max_rate
        observed = round(rate, 4)
    elif rule_type == "unique":
        if not col:
            raise ValueError("unique requires column")
        seen: dict[Any, int] = {}
        for idx, r in enumerate(rows):
            val = r.get(col)
            if _is_null(val):
                continue
            key = json.dumps(val, sort_keys=True) if isinstance(val, (dict, list)) else val
            if key in seen:
                failures.append({"row": idx, "value": val, "first_row": seen[key]})
            else:
                seen[key] = idx
        ok = len(failures) == 0
        observed = len(failures)
    elif rule_type == "between":
        if not col:
            raise ValueError("between requires column")
        low = exp.get("min")
        high = exp.get("max")
        max_fail_rate = float(exp.get("max_fail_rate", 0.0))
        checked = 0
        for idx, r in enumerate(rows):
            val = r.get(col)
            if _is_null(val):
                continue
            checked += 1
            if not _is_number(val):
                failures.append({"row": idx, "value": val, "reason": "non_numeric"})
                continue
            if (low is not None and val < float(low)) or (high is not None and val > float(high)):
                failures.append({"row": idx, "value": val, "reason": "out_of_range"})
        fail_rate = len(failures) / checked if checked else 0.0
        ok = fail_rate <= max_fail_rate
        observed = round(fail_rate, 4)
    elif rule_type == "in_set":
        if not col:
            raise ValueError("in_set requires column")
        allowed = set(exp.get("values") or [])
        for idx, r in enumerate(rows):
            val = r.get(col)
            if _is_null(val):
                continue
            if val not in allowed:
                failures.append({"row": idx, "value": val})
        ok = len(failures) == 0
        observed = len(failures)
    elif rule_type == "regex_match":
        if not col:
            raise ValueError("regex_match requires column")
        pattern = str(exp.get("pattern", ""))
        compiled = re.compile(pattern)
        for idx, r in enumerate(rows):
            val = r.get(col)
            if _is_null(val):
                continue
            if not compiled.fullmatch(str(val)):
                failures.append({"row": idx, "value": val})
        ok = len(failures) == 0
        observed = len(failures)
    elif rule_type == "freshness_max_age_sec":
        if not col:
            raise ValueError("freshness_max_age_sec requires column")
        now_ts = float(exp.get("now_ts", 0.0))
        max_age = float(exp.get("max_age_sec", 3600.0))
        ts_vals = [float(r[col]) for r in rows if _is_number(r.get(col))]
        if not ts_vals:
            ok = False
            observed = None
        else:
            age = now_ts - max(ts_vals)
            ok = age <= max_age
            observed = round(age, 2)

    return {
        "type": rule_type,
        "column": col or None,
        "severity": severity,
        "weight": weight,
        "passed": ok,
        "observed": observed,
        "failure_count": len(failures),
        "sample_failures": failures[:sample_limit],
    }


def evaluate_suite(args: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a list of expectations against tabular row dicts."""
    rows = _validate_rows(args.get("rows"))
    expectations = args.get("expectations")
    if not isinstance(expectations, list) or not expectations:
        raise ValueError("expectations must be a non-empty list")
    sample_limit = max(1, int(args.get("sample_limit", 5)))
    results = [_eval_one_expectation(rows, exp, sample_limit) for exp in expectations]
    passed_count = sum(1 for r in results if r["passed"])
    return {
        "row_count": len(rows),
        "total_expectations": len(results),
        "passed_count": passed_count,
        "failed_count": len(results) - passed_count,
        "passed": passed_count == len(results),
        "results": results,
    }


def profile_dataset(args: dict[str, Any]) -> dict[str, Any]:
    """Generate per-column null rates, uniqueness, and numeric summary stats."""
    rows = _validate_rows(args.get("rows"))
    columns = sorted({str(k) for r in rows for k in r.keys()})
    total = len(rows)
    profiles: dict[str, dict[str, Any]] = {}
    for col in columns:
        vals = [r.get(col) for r in rows]
        nulls = sum(1 for v in vals if _is_null(v))
        non_null = [v for v in vals if not _is_null(v)]
        types = Counter(type(v).__name__ for v in non_null)
        distinct_keys = {json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v for v in non_null}
        num_vals = [float(v) for v in non_null if _is_number(v)]
        entry: dict[str, Any] = {
            "null_count": nulls,
            "null_rate": round(nulls / total, 4) if total else 0.0,
            "distinct_count": len(distinct_keys),
            "unique_ratio": round(len(distinct_keys) / len(non_null), 4) if non_null else 0.0,
            "types": dict(types),
        }
        if num_vals:
            entry["min"] = round(min(num_vals), 4)
            entry["max"] = round(max(num_vals), 4)
            entry["mean"] = round(sum(num_vals) / len(num_vals), 4)
        profiles[col] = entry
    return {"row_count": total, "column_count": len(columns), "columns": profiles}


def check_freshness(args: dict[str, Any]) -> dict[str, Any]:
    """Check whether latest numeric timestamp in column meets max-age SLA."""
    rows = _validate_rows(args.get("rows"))
    col = str(args.get("timestamp_column", ""))
    if not col:
        raise ValueError("timestamp_column is required")
    now_ts = float(args.get("now_ts", 0.0))
    max_age_sec = float(args.get("max_age_sec", 0.0))
    if max_age_sec < 0.0:
        raise ValueError("max_age_sec must be >= 0")

    ts_vals = [float(r[col]) for r in rows if _is_number(r.get(col))]
    if not ts_vals:
        return {"fresh": False, "reason": "no_numeric_timestamps", "max_ts": None, "age_sec": None}
    max_ts = max(ts_vals)
    age_sec = now_ts - max_ts
    return {
        "fresh": age_sec <= max_age_sec,
        "timestamp_column": col,
        "max_ts": round(max_ts, 3),
        "age_sec": round(age_sec, 3),
        "max_age_sec": round(max_age_sec, 3),
        "breach_sec": round(max(0.0, age_sec - max_age_sec), 3),
    }


def score_quality_gate(args: dict[str, Any]) -> dict[str, Any]:
    """Compute weighted quality score and pass/warn/fail gate verdict."""
    pass_thr = float(args.get("pass_threshold", 90.0))
    warn_thr = float(args.get("warn_threshold", 70.0))
    suite = evaluate_suite(args)
    total_w = sum(r["weight"] for r in suite["results"])
    passed_w = sum(r["weight"] for r in suite["results"] if r["passed"])
    score = round((passed_w / total_w) * 100.0, 2) if total_w > 0 else 100.0
    critical_fail = any((not r["passed"]) and r["severity"] == "critical" for r in suite["results"])
    if critical_fail:
        verdict = "fail"
    elif score >= pass_thr:
        verdict = "pass"
    elif score >= warn_thr:
        verdict = "warn"
    else:
        verdict = "fail"
    return {
        "score": score,
        "verdict": verdict,
        "critical_failure": critical_fail,
        "passed_count": suite["passed_count"],
        "failed_count": suite["failed_count"],
        "results": suite["results"],
    }


def lint_expectation_suite(args: dict[str, Any]) -> dict[str, Any]:
    """Audit expectation suite rules for duplicates, unknown types, and gaps."""
    expectations = args.get("expectations")
    if not isinstance(expectations, list) or not expectations:
        raise ValueError("expectations must be a non-empty list")
    required_cols = [str(c) for c in (args.get("required_columns") or [])]

    seen_keys: set[tuple[str, str]] = set()
    covered_cols: set[str] = set()
    findings: list[dict[str, str]] = []
    score = 100

    for idx, exp in enumerate(expectations):
        if not isinstance(exp, dict):
            findings.append({"severity": "high", "issue": f"non_object_rule:{idx}", "detail": "rule must be an object"})
            score -= 20
            continue
        r_type = str(exp.get("type", ""))
        col = str(exp.get("column", ""))
        if r_type not in _KNOWN_TYPES:
            findings.append({"severity": "high", "issue": f"unknown_type:{r_type}", "detail": f"rule[{idx}] unknown type"})
            score -= 25
            continue
        if col:
            covered_cols.add(col)
        pair = (r_type, col)
        if pair in seen_keys:
            findings.append({"severity": "low", "issue": f"duplicate_rule:{r_type}:{col}", "detail": "duplicate rule on same column"})
            score -= 8
        seen_keys.add(pair)
        if r_type == "max_null_rate" and float(exp.get("max_rate", 0.05)) > 0.5:
            findings.append({"severity": "medium", "issue": f"loose_null_threshold:{col}", "detail": "max_rate > 0.5 hides major nulls"})
            score -= 12

    for req in required_cols:
        if req not in covered_cols:
            findings.append({"severity": "medium", "issue": f"uncovered_column:{req}", "detail": f"required column {req} has no rules"})
            score -= 12

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "evaluate_suite": evaluate_suite,
    "profile_dataset": profile_dataset,
    "check_freshness": check_freshness,
    "score_quality_gate": score_quality_gate,
    "lint_expectation_suite": lint_expectation_suite,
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
