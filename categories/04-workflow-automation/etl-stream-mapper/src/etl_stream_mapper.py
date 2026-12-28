"""Pure-stdlib declarative ETL record transformation pipeline with lineage and quality reporting."""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-etl-stream-mapper"

_VALID_OPS = (
    "select", "rename", "cast", "default", "coalesce",
    "split", "join", "map_lookup", "filter", "dedupe", "aggregate",
)
_VALID_CAST_TYPES = ("int", "float", "str", "bool", "list")
_VALID_AGG_FUNCS = ("count", "sum", "avg", "min", "max", "first", "last", "collect")
_VALID_FILTER_OPS = ("eq", "neq", "gt", "gte", "lt", "lte", "in", "not_null", "regex")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "run_pipeline",
        "description": "Execute a declarative chain of pure record transforms with quarantine or strict mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "steps": {"type": "array", "items": {"type": "object"}},
                "on_error": {"type": "string", "enum": ["quarantine", "strict"]},
            },
            "required": ["records", "steps"],
        },
    },
    {
        "name": "validate_schema",
        "description": "Validate records against a field schema including null-rate thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "schema": {"type": "object"},
            },
            "required": ["records", "schema"],
        },
    },
    {
        "name": "dry_run_lineage",
        "description": "Dry-run a pipeline and report step-by-step field and row lineage diffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "steps": {"type": "array", "items": {"type": "object"}},
                "sample_size": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["records", "steps"],
        },
    },
    {
        "name": "quality_report",
        "description": "Emit a comprehensive data quality report with null rates, duplicates, and rejected rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "steps": {"type": "array", "items": {"type": "object"}},
                "schema": {"type": "object"},
                "unique_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["records"],
        },
    },
    {
        "name": "preview_transform",
        "description": "Preview a single declarative transform step on sample records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "step": {"type": "object"},
            },
            "required": ["records", "step"],
        },
    },
]


def _cast_value(value: Any, target_type: str) -> Any:
    if value is None:
        return None
    if target_type == "int":
        if isinstance(value, bool):
            raise ValueError("cannot cast boolean directly to int")
        if isinstance(value, str) and "." in value:
            return int(float(value.strip()))
        return int(value)
    if target_type == "float":
        if isinstance(value, bool):
            raise ValueError("cannot cast boolean directly to float")
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError("float value must be finite")
        return parsed
    if target_type == "str":
        return str(value)
    if target_type == "bool":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("true", "1", "yes", "y"):
            return True
        if text in ("false", "0", "no", "n", ""):
            return False
        raise ValueError(f"cannot cast {value!r} to bool")
    if target_type == "list":
        if isinstance(value, list):
            return list(value)
        return [value]
    raise ValueError(f"unsupported cast type: {target_type}")


def _matches_filter(row: dict[str, Any], cond: dict[str, Any]) -> bool:
    field = str(cond["field"])
    raw_op = cond.get("cmp", cond.get("operator", "eq"))
    op = str(raw_op).strip().lower()
    if op not in _VALID_FILTER_OPS:
        raise ValueError(f"unsupported filter op: {op}")
    actual = row.get(field)
    target = cond.get("value")
    if op == "not_null":
        return actual is not None and actual != ""
    if op == "eq":
        return actual == target
    if op == "neq":
        return actual != target
    if op == "in":
        return isinstance(target, list) and actual in target
    if op == "regex":
        if actual is None:
            return False
        return re.search(str(target), str(actual)) is not None
    if actual is None or target is None:
        return False
    lhs, rhs = float(actual), float(target)
    if op == "gt":
        return lhs > rhs
    if op == "gte":
        return lhs >= rhs
    if op == "lt":
        return lhs < rhs
    return lhs <= rhs


def _apply_aggregate(rows: list[dict[str, Any]], step: dict[str, Any]) -> list[dict[str, Any]]:
    group_by = step.get("group_by", [])
    if not isinstance(group_by, list):
        raise ValueError("aggregate 'group_by' must be a list of field names")
    metrics = step.get("metrics", {})
    if not isinstance(metrics, dict) or not metrics:
        raise ValueError("aggregate 'metrics' must be a non-empty object")

    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        key = tuple(row.get(col) for col in group_by)
        groups.setdefault(key, []).append(row)

    aggregated: list[dict[str, Any]] = []
    for key, grp in groups.items():
        out_row: dict[str, Any] = {col: val for col, val in zip(group_by, key)}
        for alias, spec in metrics.items():
            if not isinstance(spec, dict):
                raise ValueError(f"metric '{alias}' must be an object")
            func = str(spec.get("func", "")).strip().lower()
            field = spec.get("field")
            if func not in _VALID_AGG_FUNCS:
                raise ValueError(f"unsupported aggregate func: {func}")
            if func == "count":
                if field:
                    out_row[alias] = sum(1 for r in grp if r.get(field) is not None)
                else:
                    out_row[alias] = len(grp)
                continue
            vals = [r.get(field) for r in grp if r.get(field) is not None]
            if func == "collect":
                out_row[alias] = vals
            elif func == "first":
                out_row[alias] = vals[0] if vals else None
            elif func == "last":
                out_row[alias] = vals[-1] if vals else None
            elif not vals:
                out_row[alias] = None
            else:
                nums = [float(v) for v in vals]
                if func == "sum":
                    out_row[alias] = round(sum(nums), 6)
                elif func == "avg":
                    out_row[alias] = round(sum(nums) / len(nums), 6)
                elif func == "min":
                    out_row[alias] = min(nums)
                elif func == "max":
                    out_row[alias] = max(nums)
        aggregated.append(out_row)
    return aggregated


def _apply_step(
    rows: list[tuple[int, dict[str, Any]]],
    step_index: int,
    step: dict[str, Any],
    on_error: str,
) -> tuple[list[tuple[int, dict[str, Any]]], list[dict[str, Any]]]:
    if not isinstance(step, dict):
        raise ValueError(f"step[{step_index}] must be an object")
    op = str(step.get("op", "")).strip().lower()
    if op not in _VALID_OPS:
        raise ValueError(f"step[{step_index}]: unsupported op '{op}'")

    rejected: list[dict[str, Any]] = []
    if op == "aggregate":
        agg_rows = _apply_aggregate([r for _, r in rows], step)
        return ([(idx, r) for idx, r in enumerate(agg_rows)], rejected)

    out_rows: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[str] = set()

    for orig_idx, raw_row in rows:
        row = copy.deepcopy(raw_row)
        try:
            if op == "select":
                fields = step.get("fields", [])
                if not isinstance(fields, list):
                    raise ValueError("select 'fields' must be a list")
                row = {f: row[f] for f in fields if f in row}
            elif op == "rename":
                mapping = step.get("mapping", {})
                if not isinstance(mapping, dict):
                    raise ValueError("rename 'mapping' must be an object")
                row = {mapping.get(k, k): v for k, v in row.items()}
            elif op == "cast":
                fields = step.get("fields", {})
                if not isinstance(fields, dict):
                    raise ValueError("cast 'fields' must be an object")
                for col, dtype in fields.items():
                    dtype_name = str(dtype).strip().lower()
                    if dtype_name not in _VALID_CAST_TYPES:
                        raise ValueError(f"unsupported cast type '{dtype_name}' for field '{col}'")
                    if col in row:
                        row[col] = _cast_value(row[col], dtype_name)
            elif op == "default":
                values = step.get("values", {})
                if not isinstance(values, dict):
                    raise ValueError("default 'values' must be an object")
                for col, default_val in values.items():
                    if col not in row or row[col] is None or row[col] == "":
                        row[col] = copy.deepcopy(default_val)
            elif op == "coalesce":
                sources = step.get("sources", [])
                target = str(step["target"])
                if not isinstance(sources, list) or not sources:
                    raise ValueError("coalesce 'sources' must be a non-empty list")
                chosen = None
                for src in sources:
                    val = row.get(src)
                    if val is not None and val != "":
                        chosen = val
                        break
                row[target] = chosen
            elif op == "split":
                field = str(step["field"])
                delim = str(step.get("delimiter", ","))
                target = str(step.get("target", field))
                strip_items = bool(step.get("strip", True))
                val = row.get(field)
                if val is None:
                    row[target] = []
                else:
                    parts = str(val).split(delim)
                    row[target] = [p.strip() for p in parts] if strip_items else parts
            elif op == "join":
                fields = step.get("fields", [])
                target = str(step["target"])
                delim = str(step.get("delimiter", " "))
                if not isinstance(fields, list) or not fields:
                    raise ValueError("join 'fields' must be a non-empty list")
                vals = [str(row[f]) for f in fields if f in row and row[f] is not None and row[f] != ""]
                row[target] = delim.join(vals)
            elif op == "map_lookup":
                field = str(step["field"])
                table = step.get("table", {})
                target = str(step.get("target", field))
                if not isinstance(table, dict):
                    raise ValueError("map_lookup 'table' must be an object")
                val = row.get(field)
                key = str(val) if val is not None else ""
                if key in table:
                    row[target] = copy.deepcopy(table[key])
                elif "default" in step:
                    row[target] = copy.deepcopy(step["default"])
                else:
                    raise ValueError(f"lookup key {val!r} not found for field '{field}'")
            elif op == "filter":
                if not _matches_filter(row, step):
                    filter_op = step.get("cmp", step.get("operator", "eq"))
                    rejected.append({
                        "row_index": orig_idx,
                        "step_index": step_index,
                        "op": op,
                        "reason": f"filtered out by condition on '{step.get('field')}' ({filter_op})",
                        "row": raw_row,
                    })
                    continue
            elif op == "dedupe":
                keys = step.get("keys")
                if keys is None:
                    sig_obj: Any = row
                elif isinstance(keys, list):
                    sig_obj = {k: row.get(k) for k in keys}
                else:
                    raise ValueError("dedupe 'keys' must be a list of field names")
                sig = json.dumps(sig_obj, sort_keys=True, ensure_ascii=False, default=str)
                if sig in seen_keys:
                    rejected.append({
                        "row_index": orig_idx,
                        "step_index": step_index,
                        "op": op,
                        "reason": "duplicate record dropped",
                        "row": raw_row,
                    })
                    continue
                seen_keys.add(sig)
            out_rows.append((orig_idx, row))
        except (KeyError, TypeError, ValueError) as exc:
            if on_error == "strict":
                raise ValueError(f"step[{step_index}] ({op}) row[{orig_idx}]: {exc}") from exc
            rejected.append({
                "row_index": orig_idx,
                "step_index": step_index,
                "op": op,
                "reason": str(exc),
                "row": raw_row,
            })

    return (out_rows, rejected)


def run_pipeline(
    records: list[dict[str, Any]],
    steps: list[dict[str, Any]],
    on_error: str = "quarantine",
) -> dict[str, Any]:
    """Run a declarative ETL transform chain over records."""
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise ValueError("records must be a list of objects")
    if not isinstance(steps, list):
        raise ValueError("steps must be a list of step objects")
    if on_error not in ("quarantine", "strict"):
        raise ValueError("on_error must be 'quarantine' or 'strict'")

    indexed: list[tuple[int, dict[str, Any]]] = [(i, copy.deepcopy(r)) for i, r in enumerate(records)]
    all_rejected: list[dict[str, Any]] = []
    step_stats: list[dict[str, Any]] = []

    for s_idx, step in enumerate(steps):
        rows_in = len(indexed)
        indexed, rejected = _apply_step(indexed, s_idx, step, on_error)
        all_rejected.extend(rejected)
        step_stats.append({
            "step_index": s_idx,
            "op": str(step.get("op", "")).strip().lower(),
            "rows_in": rows_in,
            "rows_out": len(indexed),
            "rejected_count": len(rejected),
        })

    return {
        "input_count": len(records),
        "output_count": len(indexed),
        "rejected_count": len(all_rejected),
        "records": [r for _, r in indexed],
        "rejected_rows": all_rejected,
        "step_stats": step_stats,
    }


def _check_type(value: Any, expected: str) -> bool:
    if expected == "str":
        return isinstance(value, str)
    if expected == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "float":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "bool":
        return isinstance(value, bool)
    if expected == "list":
        return isinstance(value, list)
    if expected == "dict":
        return isinstance(value, dict)
    return True


def validate_schema(records: list[dict[str, Any]], schema: dict[str, Any]) -> dict[str, Any]:
    """Validate records against field type, required, null-rate, bounds, enum, and regex rules."""
    if not isinstance(records, list):
        raise ValueError("records must be a list of objects")
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object mapping field names to rules")

    total = len(records)
    violations: list[dict[str, Any]] = []
    field_stats: dict[str, dict[str, Any]] = {}

    for field, rule in schema.items():
        if not isinstance(rule, dict):
            raise ValueError(f"schema rule for '{field}' must be an object")
        null_count = 0
        expected_type = rule.get("type")
        required = bool(rule.get("required", False))
        nullable = bool(rule.get("nullable", not required))
        max_null_rate = rule.get("max_null_rate")
        pattern = rule.get("pattern")
        enum_vals = rule.get("enum")

        for idx, rec in enumerate(records):
            val = rec.get(field) if isinstance(rec, dict) else None
            if field not in rec or val is None or val == "":
                null_count += 1
                if required and not nullable:
                    violations.append({"row_index": idx, "field": field, "rule": "required", "message": "missing or empty required field"})
                continue
            if expected_type and not _check_type(val, str(expected_type)):
                violations.append({"row_index": idx, "field": field, "rule": "type", "message": f"expected {expected_type}, got {type(val).__name__}"})
                continue
            if "min" in rule and isinstance(val, (int, float)) and not isinstance(val, bool) and val < rule["min"]:
                violations.append({"row_index": idx, "field": field, "rule": "min", "message": f"{val} < {rule['min']}"})
            if "max" in rule and isinstance(val, (int, float)) and not isinstance(val, bool) and val > rule["max"]:
                violations.append({"row_index": idx, "field": field, "rule": "max", "message": f"{val} > {rule['max']}"})
            if isinstance(enum_vals, list) and val not in enum_vals:
                violations.append({"row_index": idx, "field": field, "rule": "enum", "message": f"{val!r} not in allowed enum"})
            if pattern and re.search(str(pattern), str(val)) is None:
                violations.append({"row_index": idx, "field": field, "rule": "pattern", "message": f"{val!r} did not match /{pattern}/"})

        null_rate = (null_count / total) if total > 0 else 0.0
        if max_null_rate is not None and null_rate > float(max_null_rate):
            violations.append({
                "row_index": None,
                "field": field,
                "rule": "max_null_rate",
                "message": f"null_rate {null_rate:.4f} exceeds max_null_rate {float(max_null_rate):.4f}",
            })
        field_stats[field] = {
            "null_count": null_count,
            "null_rate": round(null_rate, 4),
            "non_null_count": total - null_count,
        }

    return {
        "valid": len(violations) == 0,
        "total_records": total,
        "violation_count": len(violations),
        "field_stats": field_stats,
        "violations": violations,
    }


def _collect_fields(rows: list[dict[str, Any]]) -> list[str]:
    fields: set[str] = set()
    for r in rows:
        fields.update(r.keys())
    return sorted(fields)


def dry_run_lineage(
    records: list[dict[str, Any]],
    steps: list[dict[str, Any]],
    sample_size: int = 2,
) -> dict[str, Any]:
    """Dry-run a pipeline and return step-by-step schema and row lineage diffs."""
    if not isinstance(records, list) or not isinstance(steps, list):
        raise ValueError("records and steps must be lists")
    sample_n = max(1, min(int(sample_size), 10))
    indexed: list[tuple[int, dict[str, Any]]] = [(i, copy.deepcopy(r)) for i, r in enumerate(records)]
    lineage: list[dict[str, Any]] = []

    for s_idx, step in enumerate(steps):
        before_rows = [r for _, r in indexed]
        fields_before = _collect_fields(before_rows)
        next_indexed, rejected = _apply_step(indexed, s_idx, step, on_error="quarantine")
        after_rows = [r for _, r in next_indexed]
        fields_after = _collect_fields(after_rows)

        lineage.append({
            "step_index": s_idx,
            "op": str(step.get("op", "")).strip().lower(),
            "rows_in": len(before_rows),
            "rows_out": len(after_rows),
            "rejected_count": len(rejected),
            "fields_before": fields_before,
            "fields_after": fields_after,
            "fields_added": sorted(set(fields_after) - set(fields_before)),
            "fields_removed": sorted(set(fields_before) - set(fields_after)),
            "sample_before": before_rows[:sample_n],
            "sample_after": after_rows[:sample_n],
        })
        indexed = next_indexed

    return {
        "input_count": len(records),
        "output_count": len(indexed),
        "initial_fields": _collect_fields(records),
        "final_fields": _collect_fields([r for _, r in indexed]),
        "lineage": lineage,
    }


def quality_report(
    records: list[dict[str, Any]],
    steps: list[dict[str, Any]] | None = None,
    schema: dict[str, Any] | None = None,
    unique_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Emit a data quality report covering null rates, duplicates, schema checks, and rejected rows."""
    if not isinstance(records, list):
        raise ValueError("records must be a list of objects")
    if steps:
        pipe = run_pipeline(records, steps, on_error="quarantine")
        evaluated_rows = pipe["records"]
        rejected_rows = pipe["rejected_rows"]
    else:
        evaluated_rows = records
        rejected_rows = []

    fields = _collect_fields(evaluated_rows)
    total = len(evaluated_rows)
    null_rates: dict[str, float] = {}
    for f in fields:
        nulls = sum(1 for r in evaluated_rows if r.get(f) is None or r.get(f) == "")
        null_rates[f] = round(nulls / total, 4) if total > 0 else 0.0

    total_cells = total * len(fields)
    empty_cells = sum(
        1 for r in evaluated_rows for f in fields if r.get(f) is None or r.get(f) == ""
    )
    completeness = round(1.0 - (empty_cells / total_cells), 4) if total_cells > 0 else 1.0

    seen: set[str] = set()
    dup_count = 0
    for r in evaluated_rows:
        sig_obj = {k: r.get(k) for k in unique_keys} if unique_keys else r
        sig = json.dumps(sig_obj, sort_keys=True, ensure_ascii=False, default=str)
        if sig in seen:
            dup_count += 1
        else:
            seen.add(sig)

    schema_result = validate_schema(evaluated_rows, schema) if schema else None
    notes: list[str] = []
    if rejected_rows:
        notes.append(f"Review {len(rejected_rows)} rejected/quarantined rows from pipeline execution.")
    high_null = [f for f, rate in null_rates.items() if rate >= 0.3]
    if high_null:
        notes.append(f"High null rates (>=30%) detected on fields: {', '.join(high_null)}.")
    if dup_count:
        notes.append(f"Detected {dup_count} duplicate records; consider adding a dedupe step.")
    if schema_result and not schema_result["valid"]:
        notes.append(f"Schema validation reported {schema_result['violation_count']} violations.")

    score = round(
        max(
            0.0,
            completeness * 100.0
            - min(30.0, len(rejected_rows) * 5.0)
            - min(20.0, dup_count * 4.0)
            - (min(30.0, schema_result["violation_count"] * 5.0) if schema_result else 0.0),
        ),
        2,
    )
    return {
        "input_count": len(records),
        "evaluated_count": total,
        "rejected_count": len(rejected_rows),
        "duplicate_count": dup_count,
        "completeness_ratio": completeness,
        "quality_score": score,
        "null_rates": null_rates,
        "schema_validation": schema_result,
        "rejected_rows": rejected_rows,
        "recommendations": notes,
    }


def preview_transform(records: list[dict[str, Any]], step: dict[str, Any]) -> dict[str, Any]:
    """Preview a single transform step on sample records."""
    if not isinstance(records, list) or not isinstance(step, dict):
        raise ValueError("records must be a list and step must be an object")
    out = run_pipeline(records, [step], on_error="quarantine")
    return {
        "op": str(step.get("op", "")).strip().lower(),
        "before": records,
        "after": out["records"],
        "rejected_rows": out["rejected_rows"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "run_pipeline":
            result = run_pipeline(args["records"], args["steps"], str(args.get("on_error", "quarantine")))
        elif tool_name == "validate_schema":
            result = validate_schema(args["records"], args["schema"])
        elif tool_name == "dry_run_lineage":
            result = dry_run_lineage(args["records"], args["steps"], int(args.get("sample_size", 2)))
        elif tool_name == "quality_report":
            result = quality_report(
                args["records"],
                steps=args.get("steps"),
                schema=args.get("schema"),
                unique_keys=args.get("unique_keys"),
            )
        elif tool_name == "preview_transform":
            result = preview_transform(args["records"], args["step"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Declarative ETL stream mapper")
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
