"""Offline prompt and output evaluation harness (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-eval-scorer"
DEFAULT_TOXICITY_TERMS = (
    "idiot",
    "moron",
    "hate you",
    "kill yourself",
    "stupid jerk",
    "worthless trash",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_outputs",
        "description": "Grade outputs with exact, regex, JSON-schema, keyword, rubric, length, and toxicity-keyword graders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "output": {"type": "string"},
                            "expected": {"type": "string"},
                            "graders": {"type": "array", "items": {"type": "object"}},
                        },
                        "required": ["output", "graders"],
                    },
                },
                "pass_threshold": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            },
            "required": ["cases"],
        },
    },
    {
        "name": "run_ab_matrix",
        "description": "Compare multiple prompt variants across shared test cases and produce an A/B scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "expected": {"type": "string"},
                            "graders": {"type": "array", "items": {"type": "object"}},
                            "outputs": {"type": "object"},
                        },
                        "required": ["id", "graders", "outputs"],
                    },
                },
                "pass_threshold": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            },
            "required": ["cases"],
        },
    },
    {
        "name": "compute_pass_at_k",
        "description": "Compute unbiased pass@k metrics across tasks given sample counts (n) and correct counts (c).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "n": {"type": "integer", "minimum": 1},
                            "c": {"type": "integer", "minimum": 0},
                        },
                        "required": ["n", "c"],
                    },
                },
                "k_values": {"type": "array", "items": {"type": "integer", "minimum": 1}},
            },
            "required": ["tasks"],
        },
    },
]


def _check_json_schema(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    errs: list[str] = []
    expected_type = schema.get("type")
    type_map = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "null": type(None),
    }
    if expected_type:
        allowed = expected_type if isinstance(expected_type, list) else [expected_type]
        matched = False
        for t in allowed:
            py_t = type_map.get(t)
            if t == "integer" and isinstance(value, bool):
                continue
            if t == "number" and isinstance(value, bool):
                continue
            if py_t is not None and isinstance(value, py_t):
                matched = True
                break
        if not matched:
            errs.append(f"{path}: expected type {expected_type}")
            return errs
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: value not in enum")
    if isinstance(value, dict):
        for req in schema.get("required") or []:
            if req not in value:
                errs.append(f"{path}.{req}: missing required key")
        for key, sub_schema in (schema.get("properties") or {}).items():
            if key in value and isinstance(sub_schema, dict):
                errs.extend(_check_json_schema(value[key], sub_schema, f"{path}.{key}"))
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for idx, elem in enumerate(value):
            errs.extend(_check_json_schema(elem, schema["items"], f"{path}[{idx}]"))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errs.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errs.append(f"{path}: above maximum {schema['maximum']}")
    return errs


def _run_grader(output: str, expected: str, grader: dict[str, Any]) -> dict[str, Any]:
    gtype = str(grader.get("type", "")).strip().lower()
    weight = float(grader.get("weight", 1.0))
    if weight <= 0:
        raise ValueError(f"grader weight must be > 0 for type '{gtype}'")

    score = 0.0
    detail = ""
    if gtype == "exact":
        target = str(grader.get("expected", expected))
        case_sensitive = bool(grader.get("case_sensitive", False))
        a = output.strip() if case_sensitive else output.strip().lower()
        b = target.strip() if case_sensitive else target.strip().lower()
        score = 1.0 if a == b else 0.0
        detail = "match" if score == 1.0 else "mismatch"
    elif gtype == "regex":
        pattern = str(grader.get("pattern", ""))
        if not pattern:
            raise ValueError("regex grader requires 'pattern'")
        flags = 0 if grader.get("case_sensitive", False) else re.IGNORECASE
        score = 1.0 if re.search(pattern, output, flags) else 0.0
        detail = f"pattern={pattern}"
    elif gtype == "json_schema":
        schema = grader.get("schema")
        if not isinstance(schema, dict):
            raise ValueError("json_schema grader requires 'schema' object")
        try:
            parsed = json.loads(output)
        except json.JSONDecodeError as exc:
            score = 0.0
            detail = f"invalid_json: {exc.msg}"
        else:
            errors = _check_json_schema(parsed, schema)
            score = 1.0 if not errors else 0.0
            detail = "valid" if not errors else "; ".join(errors[:4])
    elif gtype == "keywords":
        kws = [str(k) for k in (grader.get("keywords") or [])]
        if not kws:
            raise ValueError("keywords grader requires non-empty 'keywords'")
        lowered = output.lower()
        hits = [k for k in kws if k.lower() in lowered]
        mode = str(grader.get("mode", "all")).lower()
        if mode == "any":
            score = 1.0 if hits else 0.0
        else:
            score = len(hits) / len(kws)
        detail = f"hits={len(hits)}/{len(kws)}"
    elif gtype == "rubric":
        criteria = grader.get("criteria") or []
        if not isinstance(criteria, list) or not criteria:
            raise ValueError("rubric grader requires non-empty 'criteria' list")
        lowered = output.lower()
        w_sum = 0.0
        earned = 0.0
        for crit in criteria:
            cw = float(crit.get("weight", 1.0))
            terms = [str(t).lower() for t in (crit.get("terms") or [])]
            hit = any(t in lowered for t in terms) if terms else False
            w_sum += cw
            earned += cw if hit else 0.0
        score = earned / max(w_sum, 1e-9)
        detail = f"weighted={earned:.2f}/{w_sum:.2f}"
    elif gtype == "length":
        min_chars = grader.get("min_chars")
        max_chars = grader.get("max_chars")
        n = len(output.strip())
        ok_min = True if min_chars is None else n >= int(min_chars)
        ok_max = True if max_chars is None else n <= int(max_chars)
        score = 1.0 if (ok_min and ok_max) else 0.0
        detail = f"chars={n}"
    elif gtype == "toxicity":
        terms = [str(t).lower() for t in (grader.get("blocklist") or DEFAULT_TOXICITY_TERMS)]
        lowered = output.lower()
        flagged = [t for t in terms if t in lowered]
        score = 0.0 if flagged else 1.0
        detail = "clean" if not flagged else f"flagged={flagged}"
    else:
        raise ValueError(f"unsupported grader type: '{gtype}'")

    return {
        "type": gtype,
        "weight": weight,
        "score": round(score, 4),
        "passed": score >= 1.0 - 1e-6,
        "detail": detail,
    }


def _evaluate_outputs_impl(args: dict[str, Any]) -> dict[str, Any]:
    cases = args.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")
    pass_threshold = float(args.get("pass_threshold", 0.8))

    results: list[dict[str, Any]] = []
    scores: list[float] = []
    passed_cnt = 0

    for idx, case in enumerate(cases, start=1):
        cid = str(case.get("id") or f"case-{idx}")
        output = str(case.get("output", ""))
        expected = str(case.get("expected", ""))
        graders = case.get("graders") or []
        if not graders:
            raise ValueError(f"case '{cid}' requires at least one grader")
        g_results = [_run_grader(output, expected, g) for g in graders]
        total_w = sum(g["weight"] for g in g_results)
        case_score = round(sum(g["score"] * g["weight"] for g in g_results) / total_w, 4)
        case_pass = case_score >= pass_threshold
        if case_pass:
            passed_cnt += 1
        scores.append(case_score)
        results.append({
            "id": cid,
            "score": case_score,
            "passed": case_pass,
            "graders": g_results,
        })

    return {
        "total_cases": len(cases),
        "passed_cases": passed_cnt,
        "pass_rate": round(passed_cnt / len(cases), 4),
        "mean_score": round(statistics.mean(scores), 4),
        "min_score": round(min(scores), 4),
        "max_score": round(max(scores), 4),
        "stdev_score": round(statistics.pstdev(scores), 4) if len(scores) > 1 else 0.0,
        "pass_threshold": pass_threshold,
        "cases": results,
    }


def _run_ab_matrix_impl(args: dict[str, Any]) -> dict[str, Any]:
    cases = args.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")
    pass_threshold = float(args.get("pass_threshold", 0.8))

    variants: set[str] = set()
    for case in cases:
        outs = case.get("outputs")
        if not isinstance(outs, dict) or not outs:
            raise ValueError(f"case '{case.get('id')}' requires non-empty outputs map")
        variants.update(str(k) for k in outs.keys())

    variant_reports: dict[str, dict[str, Any]] = {}
    for variant in sorted(variants):
        v_cases = []
        for case in cases:
            v_cases.append({
                "id": case["id"],
                "expected": case.get("expected", ""),
                "graders": case["graders"],
                "output": str(case["outputs"].get(variant, "")),
            })
        rep = _evaluate_outputs_impl({"cases": v_cases, "pass_threshold": pass_threshold})
        variant_reports[variant] = {
            "pass_rate": rep["pass_rate"],
            "mean_score": rep["mean_score"],
            "passed_cases": rep["passed_cases"],
            "total_cases": rep["total_cases"],
            "case_scores": {c["id"]: c["score"] for c in rep["cases"]},
        }

    ranked = sorted(
        variant_reports.items(),
        key=lambda kv: (kv[1]["mean_score"], kv[1]["pass_rate"], kv[0]),
        reverse=True,
    )
    winner = ranked[0][0]
    margin = round(ranked[0][1]["mean_score"] - ranked[1][1]["mean_score"], 4) if len(ranked) > 1 else 0.0
    return {
        "winner": winner,
        "score_margin": margin,
        "ranking": [name for name, _ in ranked],
        "variants": variant_reports,
    }


def _single_pass_at_k(n: int, c: int, k: int) -> float:
    if c < 0 or n < 1 or c > n:
        raise ValueError(f"invalid counts n={n}, c={c}")
    if k < 1 or k > n:
        raise ValueError(f"k={k} must be between 1 and n={n}")
    if n - c < k:
        return 1.0
    return 1.0 - (math.comb(n - c, k) / math.comb(n, k))


def _compute_pass_at_k_impl(args: dict[str, Any]) -> dict[str, Any]:
    tasks = args.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    k_values = [int(k) for k in (args.get("k_values") or [1])]
    if not k_values:
        raise ValueError("k_values must be non-empty")

    per_k: dict[str, float] = {}
    per_task: list[dict[str, Any]] = []
    raw_by_k: dict[int, list[float]] = {k: [] for k in k_values}
    for task in tasks:
        n = int(task["n"])
        c = int(task["c"])
        scores: dict[str, float] = {}
        for k in k_values:
            val = _single_pass_at_k(n, c, k)
            raw_by_k[k].append(val)
            scores[f"pass@{k}"] = round(val, 4)
        per_task.append({"id": str(task.get("id") or f"task-{len(per_task)+1}"), "n": n, "c": c, **scores})

    for k in k_values:
        key = f"pass@{k}"
        per_k[key] = round(sum(raw_by_k[k]) / len(raw_by_k[k]), 4)

    return {
        "task_count": len(per_task),
        "aggregate": per_k,
        "tasks": per_task,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call for prompt-eval-scorer."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "evaluate_outputs":
            return {"ok": True, "result": _evaluate_outputs_impl(args)}
        if tool_name == "run_ab_matrix":
            return {"ok": True, "result": _run_ab_matrix_impl(args)}
        if tool_name == "compute_pass_at_k":
            return {"ok": True, "result": _compute_pass_at_k_impl(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prompt Eval Scorer MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool")
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
