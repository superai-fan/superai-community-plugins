"""Pure-stdlib LLM structured output grader and schema drift tracker."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-structured-out-eval"

_FENCE_RE = re.compile(r"```(?:json|yaml|yml|csv)?\s*\n?(.*?)\s*```", re.DOTALL | re.IGNORECASE)
_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(?:\d+\.\d+|\d+[eE][+-]?\d+)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "grade_output",
        "description": "Grade a single JSON, YAML-lite, or CSV output against a target schema and optional expected object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string"},
                "format": {"type": "string", "enum": ["json", "yaml", "csv", "auto"]},
                "schema": {"type": "object"},
                "expected": {"description": "Optional expected reference object or row list."},
            },
            "required": ["raw"],
        },
    },
    {
        "name": "evaluate_run",
        "description": "Evaluate a batch of outputs for a model run and compute aggregate quality metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "schema": {"type": "object"},
                "format": {"type": "string", "enum": ["json", "yaml", "csv", "auto"]},
                "run_id": {"type": "string"},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "detect_schema_drift",
        "description": "Compare field presence and observed value types across baseline and candidate record lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_records": {"type": "array", "items": {"type": "object"}},
                "candidate_records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["baseline_records", "candidate_records"],
        },
    },
    {
        "name": "compare_runs",
        "description": "Compare two evaluate_run outputs and report deltas, drift, and regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_run": {"type": "object"},
                "candidate_run": {"type": "object"},
            },
            "required": ["baseline_run", "candidate_run"],
        },
    },
    {
        "name": "parse_structured",
        "description": "Parse JSON, YAML-lite, or CSV text into structured Python data.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string"},
                "format": {"type": "string", "enum": ["json", "yaml", "csv", "auto"]},
            },
            "required": ["raw"],
        },
    },
]


def _strip_fence(text: str) -> str:
    stripped = text.strip()
    match = _FENCE_RE.search(stripped)
    return match.group(1).strip() if match else stripped


def _parse_scalar(val: str) -> Any:
    s = val.strip()
    if not s:
        return ""
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    if _INT_RE.match(s):
        return int(s)
    if _FLOAT_RE.match(s):
        return float(s)
    if s.startswith("[") and s.endswith("]"):
        try:
            return json.loads(s)
        except json.JSONDecodeError:
            inner = s[1:-1].strip()
            return [_parse_scalar(p) for p in inner.split(",")] if inner else []
    return s


def _parse_yaml_lite(text: str) -> Any:
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        raise ValueError("Empty YAML content")
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
    last_key: str | None = None

    for idx, line in enumerate(lines):
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if stripped.startswith("- "):
            item_val = _parse_scalar(stripped[2:])
            target_dict = stack[-1][1]
            if last_key is None:
                raise ValueError("List item without preceding key in YAML-lite")
            if not isinstance(target_dict.get(last_key), list):
                target_dict[last_key] = []
            target_dict[last_key].append(item_val)
            continue
        if ":" not in stripped:
            raise ValueError(f"Invalid YAML-lite line: '{stripped}'")
        key, _, raw_val = stripped.partition(":")
        key = key.strip().strip('"').strip("'")
        if not key:
            raise ValueError("Empty key in YAML-lite")
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        current = stack[-1][1]
        if not raw_val.strip():
            next_stripped = lines[idx + 1].strip() if idx + 1 < len(lines) else ""
            if next_stripped.startswith("- "):
                current[key] = []
                last_key = key
            else:
                child: dict[str, Any] = {}
                current[key] = child
                stack.append((indent, child))
                last_key = key
        else:
            current[key] = _parse_scalar(raw_val)
            last_key = key
    return root


def _parse_csv_text(text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV input has no header row")
    rows: list[dict[str, Any]] = []
    for row in reader:
        parsed_row: dict[str, Any] = {}
        for k, v in row.items():
            if k is None:
                continue
            parsed_row[k.strip()] = _parse_scalar(v) if isinstance(v, str) else v
        rows.append(parsed_row)
    return rows


def _detect_format(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith(("{", "[")):
        return "json"
    first_line = stripped.splitlines()[0] if stripped else ""
    if "," in first_line and ":" not in first_line:
        return "csv"
    return "yaml"


def parse_structured(raw: str, fmt: str = "auto") -> dict[str, Any]:
    """Parse JSON, YAML-lite, or CSV text into structured Python data."""
    if not isinstance(raw, str):
        raise ValueError("raw must be a string")
    if fmt not in ("json", "yaml", "csv", "auto"):
        raise ValueError("format must be 'json', 'yaml', 'csv', or 'auto'")
    body = _strip_fence(raw)
    if not body:
        return {"parsed_ok": False, "format": fmt, "data": None, "error": "Empty output"}

    detected = _detect_format(body) if fmt == "auto" else fmt
    try:
        if detected == "json":
            data = json.loads(body)
        elif detected == "yaml":
            data = _parse_yaml_lite(body)
        else:
            data = _parse_csv_text(body)
        return {"parsed_ok": True, "format": detected, "data": data, "error": None}
    except (json.JSONDecodeError, ValueError) as exc:
        return {"parsed_ok": False, "format": detected, "data": None, "error": str(exc)}


def _json_type_name(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, int):
        return "integer"
    if isinstance(val, float):
        return "number"
    if isinstance(val, str):
        return "string"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return type(val).__name__


def _type_matches(val: Any, expected: str) -> bool:
    if expected == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    return _json_type_name(val) == expected


def _inspect_against_schema(data: Any, schema: dict[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    enum_total = 0
    enum_valid = 0
    required_total = 0
    required_present = 0
    extra_keys: list[str] = []
    total_keys = 0
    type_total = 0
    type_valid = 0

    expected_type = schema.get("type")
    if isinstance(expected_type, str):
        type_total += 1
        if _type_matches(data, expected_type):
            type_valid += 1
        else:
            issues.append({"path": "$", "code": "type_mismatch", "detail": f"expected {expected_type}, got {_json_type_name(data)}"})

    if isinstance(data, dict):
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        req_list = schema.get("required", []) if isinstance(schema.get("required"), list) else []
        required_total = len(req_list)
        for req in req_list:
            if req in data and data[req] is not None:
                required_present += 1
            else:
                issues.append({"path": f"$.{req}", "code": "missing_required", "detail": f"missing or null required key '{req}'"})
        total_keys = len(data)
        if props:
            for k in data:
                if k not in props:
                    extra_keys.append(k)
                    issues.append({"path": f"$.{k}", "code": "extra_key", "detail": f"unexpected key '{k}'"})
        for k, pschema in props.items():
            if k not in data or not isinstance(pschema, dict):
                continue
            val = data[k]
            ptype = pschema.get("type")
            if isinstance(ptype, str):
                type_total += 1
                if _type_matches(val, ptype):
                    type_valid += 1
                else:
                    issues.append({"path": f"$.{k}", "code": "type_mismatch", "detail": f"expected {ptype}, got {_json_type_name(val)}"})
            if "enum" in pschema and isinstance(pschema["enum"], list):
                enum_total += 1
                if val in pschema["enum"]:
                    enum_valid += 1
                else:
                    issues.append({"path": f"$.{k}", "code": "enum_invalid", "detail": f"{val!r} not in {pschema['enum']!r}"})

    return {
        "required_coverage": round((required_present / required_total) if required_total else 1.0, 4),
        "type_validity": round((type_valid / type_total) if type_total else 1.0, 4),
        "enum_validity": round((enum_valid / enum_total) if enum_total else 1.0, 4),
        "extra_key_rate": round((len(extra_keys) / total_keys) if total_keys else 0.0, 4),
        "extra_keys": extra_keys,
        "issues": issues,
    }


def _field_accuracy(actual: Any, expected: Any) -> float | None:
    if expected is None:
        return None
    if isinstance(expected, dict) and isinstance(actual, dict):
        if not expected:
            return 1.0
        hits = sum(1 for k, v in expected.items() if k in actual and actual[k] == v)
        return round(hits / len(expected), 4)
    return 1.0 if actual == expected else 0.0


def grade_output(
    raw: str,
    fmt: str = "auto",
    schema: dict[str, Any] | None = None,
    expected: Any = None,
) -> dict[str, Any]:
    """Grade a single structured output string against schema and expected fields."""
    parsed = parse_structured(raw, fmt=fmt)
    if not parsed["parsed_ok"]:
        return {
            "parsed_ok": False,
            "format": parsed["format"],
            "overall_score": 0.0,
            "required_coverage": 0.0,
            "type_validity": 0.0,
            "enum_validity": 0.0,
            "extra_key_rate": 0.0,
            "field_accuracy": 0.0 if expected is not None else None,
            "issues": [{"path": "$", "code": "parse_error", "detail": parsed["error"] or "parse failed"}],
            "parsed_data": None,
        }

    data = parsed["data"]
    if schema is not None:
        if not isinstance(schema, dict):
            raise ValueError("schema must be an object")
        sample_obj = data[0] if (parsed["format"] == "csv" and isinstance(data, list) and data and schema.get("type") == "object") else data
        s_metrics = _inspect_against_schema(sample_obj, schema)
    else:
        s_metrics = {
            "required_coverage": 1.0,
            "type_validity": 1.0,
            "enum_validity": 1.0,
            "extra_key_rate": 0.0,
            "extra_keys": [],
            "issues": [],
        }

    acc = _field_accuracy(data, expected)
    components = [
        1.0,  # parsed_ok
        s_metrics["required_coverage"],
        s_metrics["type_validity"],
        s_metrics["enum_validity"],
        max(0.0, 1.0 - s_metrics["extra_key_rate"]),
    ]
    if acc is not None:
        components.append(acc)
    overall = round(sum(components) / len(components), 4)

    return {
        "parsed_ok": True,
        "format": parsed["format"],
        "overall_score": overall,
        "required_coverage": s_metrics["required_coverage"],
        "type_validity": s_metrics["type_validity"],
        "enum_validity": s_metrics["enum_validity"],
        "extra_key_rate": s_metrics["extra_key_rate"],
        "extra_keys": s_metrics["extra_keys"],
        "field_accuracy": acc,
        "issues": s_metrics["issues"],
        "parsed_data": data,
    }


def _collect_shape(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = {}
    n = len(records)
    for rec in records:
        if not isinstance(rec, dict):
            continue
        for k, v in rec.items():
            entry = stats.setdefault(k, {"present": 0, "types": set()})
            entry["present"] += 1
            entry["types"].add(_json_type_name(v))
    return {
        k: {"presence_rate": round(v["present"] / n, 4) if n else 0.0, "types": sorted(v["types"])}
        for k, v in stats.items()
    }


def detect_schema_drift(
    baseline_records: list[dict[str, Any]],
    candidate_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Detect added/removed keys and observed value type shifts between two record sets."""
    if not isinstance(baseline_records, list) or not isinstance(candidate_records, list):
        raise ValueError("baseline_records and candidate_records must be lists")
    base_shape = _collect_shape(baseline_records)
    cand_shape = _collect_shape(candidate_records)
    base_keys = set(base_shape.keys())
    cand_keys = set(cand_shape.keys())

    added = sorted(cand_keys - base_keys)
    removed = sorted(base_keys - cand_keys)
    type_shifts: list[dict[str, Any]] = []
    presence_shifts: list[dict[str, Any]] = []

    for k in sorted(base_keys & cand_keys):
        if base_shape[k]["types"] != cand_shape[k]["types"]:
            type_shifts.append({
                "field": k,
                "baseline_types": base_shape[k]["types"],
                "candidate_types": cand_shape[k]["types"],
            })
        delta = round(cand_shape[k]["presence_rate"] - base_shape[k]["presence_rate"], 4)
        if abs(delta) >= 0.2:
            presence_shifts.append({"field": k, "delta_presence": delta})

    has_drift = bool(added or removed or type_shifts or presence_shifts)
    return {
        "has_drift": has_drift,
        "added_keys": added,
        "removed_keys": removed,
        "type_shifts": type_shifts,
        "presence_shifts": presence_shifts,
    }


def evaluate_run(
    samples: list[dict[str, Any]],
    schema: dict[str, Any] | None = None,
    fmt: str = "auto",
    run_id: str = "run-1",
) -> dict[str, Any]:
    """Evaluate a batch of outputs for a run and emit summary metrics and parsed records."""
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list")
    graded: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []
    for idx, sample in enumerate(samples):
        if not isinstance(sample, dict) or "raw" not in sample:
            raise ValueError(f"sample {idx} must be an object containing 'raw'")
        g = grade_output(
            raw=str(sample["raw"]),
            fmt=str(sample.get("format", fmt)),
            schema=sample.get("schema", schema),
            expected=sample.get("expected"),
        )
        g["sample_id"] = str(sample.get("id", f"s-{idx}"))
        graded.append(g)
        if g["parsed_ok"] and isinstance(g["parsed_data"], dict):
            records.append(g["parsed_data"])

    n = len(graded)
    acc_vals = [g["field_accuracy"] for g in graded if g["field_accuracy"] is not None]
    return {
        "run_id": run_id,
        "sample_count": n,
        "parse_success_rate": round(sum(1 for g in graded if g["parsed_ok"]) / n, 4),
        "mean_overall_score": round(sum(g["overall_score"] for g in graded) / n, 4),
        "mean_required_coverage": round(sum(g["required_coverage"] for g in graded) / n, 4),
        "mean_enum_validity": round(sum(g["enum_validity"] for g in graded) / n, 4),
        "mean_extra_key_rate": round(sum(g["extra_key_rate"] for g in graded) / n, 4),
        "mean_field_accuracy": round(sum(acc_vals) / len(acc_vals), 4) if acc_vals else None,
        "parsed_records": records,
        "results": graded,
    }


def compare_runs(baseline_run: dict[str, Any], candidate_run: dict[str, Any]) -> dict[str, Any]:
    """Compare two evaluate_run outputs and flag regressions and schema drift."""
    if not isinstance(baseline_run, dict) or not isinstance(candidate_run, dict):
        raise ValueError("baseline_run and candidate_run must be objects")
    metrics = (
        "parse_success_rate",
        "mean_overall_score",
        "mean_required_coverage",
        "mean_enum_validity",
        "mean_extra_key_rate",
    )
    deltas: dict[str, float] = {}
    regressions: list[str] = []
    for m in metrics:
        bval = float(baseline_run.get(m, 0.0))
        cval = float(candidate_run.get(m, 0.0))
        delta = round(cval - bval, 4)
        deltas[m] = delta
        if m == "mean_extra_key_rate":
            if delta > 0.01:
                regressions.append(f"{m} worsened by {delta:+.4f}")
        elif delta < -0.01:
            regressions.append(f"{m} dropped by {delta:+.4f}")

    drift = detect_schema_drift(
        baseline_run.get("parsed_records", []),
        candidate_run.get("parsed_records", []),
    )
    return {
        "baseline_run_id": baseline_run.get("run_id", "baseline"),
        "candidate_run_id": candidate_run.get("run_id", "candidate"),
        "deltas": deltas,
        "regressions": regressions,
        "has_regression": bool(regressions),
        "schema_drift": drift,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "grade_output":
            result = grade_output(
                raw=args["raw"],
                fmt=str(args.get("format", "auto")),
                schema=args.get("schema"),
                expected=args.get("expected"),
            )
        elif tool_name == "evaluate_run":
            result = evaluate_run(
                samples=args["samples"],
                schema=args.get("schema"),
                fmt=str(args.get("format", "auto")),
                run_id=str(args.get("run_id", "run-1")),
            )
        elif tool_name == "detect_schema_drift":
            result = detect_schema_drift(args["baseline_records"], args["candidate_records"])
        elif tool_name == "compare_runs":
            result = compare_runs(args["baseline_run"], args["candidate_run"])
        elif tool_name == "parse_structured":
            result = parse_structured(args["raw"], fmt=str(args.get("format", "auto")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="LLM structured output grader and drift tracker")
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
