"""Pure-stdlib offline Airflow-style Python/JSON DAG configuration linter."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-airflow-dag-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_python_dag",
        "description": "Statically lint Airflow-style Python DAG source code via AST.",
        "input_schema": {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string"},
            },
        },
    },
    {
        "name": "lint_json_dag",
        "description": "Validate a JSON DAG definition for safety, retries, SLA, and topology defects.",
        "input_schema": {
            "type": "object",
            "required": ["dag"],
            "properties": {
                "dag": {"type": "object"},
                "max_fan_in": {"type": "integer"},
                "max_fan_out": {"type": "integer"},
            },
        },
    },
    {
        "name": "check_fan_shape",
        "description": "Analyze task dependency graph for wide fan-in, wide fan-out, cycles, and orphans.",
        "input_schema": {
            "type": "object",
            "required": ["tasks"],
            "properties": {
                "tasks": {"type": "array"},
                "max_fan_in": {"type": "integer"},
                "max_fan_out": {"type": "integer"},
            },
        },
    },
    {
        "name": "estimate_backfill_burst",
        "description": "Estimate historical backfill run count when catchup=True is enabled.",
        "input_schema": {
            "type": "object",
            "required": ["schedule_interval_min", "lookback_hours"],
            "properties": {
                "schedule_interval_min": {"type": "number"},
                "lookback_hours": {"type": "number"},
                "catchup": {"type": "boolean"},
                "max_active_runs": {"type": "integer"},
            },
        },
    },
    {
        "name": "score_dag_batch",
        "description": "Lint and rank a batch of JSON DAG definitions by readiness score.",
        "input_schema": {
            "type": "object",
            "required": ["dags"],
            "properties": {
                "dags": {"type": "array"},
            },
        },
    },
]

_DEDUCTIONS = {"high": 25, "medium": 14, "low": 7}


def _score_findings(findings: list[dict[str, str]]) -> tuple[int, str]:
    score = max(0, 100 - sum(_DEDUCTIONS.get(f["severity"], 10) for f in findings))
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return score, grade


def _is_dynamic_now_call(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn = sub.func
            if isinstance(fn, ast.Attribute) and fn.attr in {"now", "today", "utcnow"}:
                return True
            if isinstance(fn, ast.Name) and fn.id in {"days_ago"}:
                return True
    return False


def lint_python_dag(args: dict[str, Any]) -> dict[str, Any]:
    """Lint Python DAG source strictly using ast.parse (never executes code)."""
    source = args.get("source")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source must be a non-empty string")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {
            "valid_syntax": False,
            "score": 0,
            "grade": "fail",
            "findings": [{"severity": "high", "rule": "syntax_error", "detail": str(exc)}],
        }

    findings: list[dict[str, str]] = []
    dag_calls: list[ast.Call] = []
    has_owner = False
    has_retries = False
    has_sla = False
    has_catchup_false = False
    has_dynamic_start = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn_name = ""
            if isinstance(node.func, ast.Name):
                fn_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                fn_name = node.func.attr
            if fn_name in {"DAG", "dag"}:
                dag_calls.append(node)
                kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg}
                if "catchup" in kw_map and isinstance(kw_map["catchup"], ast.Constant) and kw_map["catchup"].value is False:
                    has_catchup_false = True
                if "start_date" in kw_map and _is_dynamic_now_call(kw_map["start_date"]):
                    has_dynamic_start = True
                if "default_args" in kw_map and isinstance(kw_map["default_args"], ast.Dict):
                    for k_node in kw_map["default_args"].keys:
                        if isinstance(k_node, ast.Constant):
                            if k_node.value == "owner":
                                has_owner = True
                            elif k_node.value == "retries":
                                has_retries = True
                            elif k_node.value == "sla":
                                has_sla = True
                if "sla_miss_callback" in kw_map:
                    has_sla = True
        elif isinstance(node, ast.keyword):
            if node.arg == "owner":
                has_owner = True
            elif node.arg == "retries":
                has_retries = True
            elif node.arg in {"sla", "sla_miss_callback"}:
                has_sla = True
        elif isinstance(node, ast.Dict):
            for k_node in node.keys:
                if isinstance(k_node, ast.Constant) and isinstance(k_node.value, str):
                    if k_node.value == "owner":
                        has_owner = True
                    elif k_node.value == "retries":
                        has_retries = True
                    elif k_node.value == "sla":
                        has_sla = True

    if not dag_calls:
        findings.append({"severity": "medium", "rule": "no_dag_declaration", "detail": "no DAG() or @dag call detected"})
    if not has_catchup_false:
        findings.append({"severity": "high", "rule": "missing_catchup_false", "detail": "explicit catchup=False recommended"})
    if has_dynamic_start:
        findings.append({"severity": "high", "rule": "dynamic_start_date", "detail": "start_date uses dynamic now()/today()/days_ago()"})
    if not has_owner:
        findings.append({"severity": "medium", "rule": "missing_owner", "detail": "owner not configured in default_args or tasks"})
    if not has_retries:
        findings.append({"severity": "medium", "rule": "missing_retries", "detail": "retries not configured for transient failures"})
    if not has_sla:
        findings.append({"severity": "low", "rule": "missing_sla", "detail": "no sla or sla_miss_callback defined"})

    score, grade = _score_findings(findings)
    return {
        "valid_syntax": True,
        "dag_declaration_count": len(dag_calls),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def check_fan_shape(args: dict[str, Any]) -> dict[str, Any]:
    """Inspect DAG task graph for wide fan-in/fan-out, cycles, and orphans."""
    tasks = args.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    max_fan_in = max(1, int(args.get("max_fan_in", 5)))
    max_fan_out = max(1, int(args.get("max_fan_out", 5)))

    ids: set[str] = set()
    indeg: dict[str, int] = {}
    outdeg: dict[str, int] = {}
    adj: dict[str, list[str]] = {}
    for raw in tasks:
        if not isinstance(raw, dict) or not raw.get("id"):
            raise ValueError("each task requires a non-empty id")
        tid = str(raw["id"])
        ids.add(tid)
        indeg[tid] = 0
        outdeg[tid] = 0
        adj[tid] = []

    unknown_deps: list[str] = []
    for raw in tasks:
        tid = str(raw["id"])
        for dep in raw.get("deps", []):
            dep_id = str(dep)
            if dep_id not in ids:
                unknown_deps.append(f"{tid}->{dep_id}")
                continue
            adj[dep_id].append(tid)
            indeg[tid] += 1
            outdeg[dep_id] += 1

    # Detect cycles via Kahn sort.
    tmp_in = dict(indeg)
    q = deque(tid for tid, d in tmp_in.items() if d == 0)
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            tmp_in[nxt] -= 1
            if tmp_in[nxt] == 0:
                q.append(nxt)
    has_cycle = visited != len(ids)

    wide_in = sorted(tid for tid, d in indeg.items() if d > max_fan_in)
    wide_out = sorted(tid for tid, d in outdeg.items() if d > max_fan_out)
    orphans = sorted(tid for tid in ids if indeg[tid] == 0 and outdeg[tid] == 0) if len(ids) > 1 else []
    return {
        "task_count": len(ids),
        "has_cycle": has_cycle,
        "unknown_deps": unknown_deps,
        "wide_fan_in_tasks": wide_in,
        "wide_fan_out_tasks": wide_out,
        "orphan_tasks": orphans,
        "max_observed_fan_in": max(indeg.values(), default=0),
        "max_observed_fan_out": max(outdeg.values(), default=0),
    }


def lint_json_dag(args: dict[str, Any]) -> dict[str, Any]:
    """Audit a JSON DAG definition object for operational best practices."""
    dag = args.get("dag")
    if not isinstance(dag, dict):
        raise ValueError("dag must be an object")
    findings: list[dict[str, str]] = []
    dag_id = str(dag.get("dag_id", "")).strip()
    if not dag_id:
        findings.append({"severity": "high", "rule": "missing_dag_id", "detail": "dag_id must be set"})
    if dag.get("catchup", True) is not False:
        findings.append({"severity": "high", "rule": "catchup_enabled", "detail": "set catchup=false to avoid backfill storms"})
    if not str(dag.get("owner", "")).strip():
        findings.append({"severity": "medium", "rule": "missing_owner", "detail": "owner metadata is required for alerting"})
    if int(dag.get("retries", 0)) < 1:
        findings.append({"severity": "medium", "rule": "no_retries", "detail": "configure retries >= 1 for transient recovery"})
    if not dag.get("sla_minutes"):
        findings.append({"severity": "low", "rule": "missing_sla", "detail": "define sla_minutes for timeliness tracking"})
    if str(dag.get("start_date", "")).lower() in {"now", "today", "dynamic"}:
        findings.append({"severity": "high", "rule": "dynamic_start_date", "detail": "use a fixed ISO start_date"})

    tasks = dag.get("tasks") or []
    shape: dict[str, Any] | None = None
    if tasks:
        shape = check_fan_shape(
            {
                "tasks": tasks,
                "max_fan_in": args.get("max_fan_in", 5),
                "max_fan_out": args.get("max_fan_out", 5),
            }
        )
        if shape["has_cycle"]:
            findings.append({"severity": "high", "rule": "dependency_cycle", "detail": "DAG contains a dependency cycle"})
        if shape["wide_fan_in_tasks"]:
            findings.append({"severity": "medium", "rule": "wide_fan_in", "detail": f"tasks exceed fan-in: {shape['wide_fan_in_tasks']}"})
        if shape["wide_fan_out_tasks"]:
            findings.append({"severity": "low", "rule": "wide_fan_out", "detail": f"tasks exceed fan-out: {shape['wide_fan_out_tasks']}"})
        if shape["orphan_tasks"]:
            findings.append({"severity": "low", "rule": "orphan_tasks", "detail": f"disconnected tasks: {shape['orphan_tasks']}"})

    score, grade = _score_findings(findings)
    return {
        "dag_id": dag_id or None,
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "topology": shape,
    }


def estimate_backfill_burst(args: dict[str, Any]) -> dict[str, Any]:
    """Estimate number of queued backfill runs when catchup is enabled."""
    interval_min = float(args.get("schedule_interval_min", 0.0))
    lookback_hours = float(args.get("lookback_hours", 0.0))
    if interval_min <= 0.0 or lookback_hours < 0.0:
        raise ValueError("schedule_interval_min must be > 0 and lookback_hours >= 0")
    catchup = bool(args.get("catchup", True))
    max_active = max(1, int(args.get("max_active_runs", 16)))

    if not catchup:
        return {"catchup": False, "estimated_runs": 1, "waves_required": 1, "risk": "low"}
    total_runs = max(1, int((lookback_hours * 60.0) // interval_min))
    waves = (total_runs + max_active - 1) // max_active
    risk = "high" if total_runs >= 100 else ("medium" if total_runs >= 20 else "low")
    return {
        "catchup": True,
        "estimated_runs": total_runs,
        "max_active_runs": max_active,
        "waves_required": waves,
        "risk": risk,
    }


def score_dag_batch(args: dict[str, Any]) -> dict[str, Any]:
    """Audit a batch of JSON DAG definitions and aggregate pass/warn/fail counts."""
    dags = args.get("dags")
    if not isinstance(dags, list) or not dags:
        raise ValueError("dags must be a non-empty list")
    reports = [lint_json_dag({"dag": d}) for d in dags]
    reports.sort(key=lambda r: r["score"])
    return {
        "total_dags": len(reports),
        "pass_count": sum(1 for r in reports if r["grade"] == "pass"),
        "warn_count": sum(1 for r in reports if r["grade"] == "warn"),
        "fail_count": sum(1 for r in reports if r["grade"] == "fail"),
        "avg_score": round(sum(r["score"] for r in reports) / len(reports), 2),
        "reports": reports,
    }


_DISPATCH = {
    "lint_python_dag": lint_python_dag,
    "lint_json_dag": lint_json_dag,
    "check_fan_shape": check_fan_shape,
    "estimate_backfill_burst": estimate_backfill_burst,
    "score_dag_batch": score_dag_batch,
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
