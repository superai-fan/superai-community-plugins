"""Pure-stdlib offline plugin tool-contract validator, edge-case generator, and latency benchmark suite."""

from __future__ import annotations

import argparse
import copy
import json
import math
import statistics
import sys
import time
from typing import Any, Callable

PLUGIN_ID = "superai-plugin-bench-suite"

VALID_TYPES: frozenset[str] = frozenset({"object", "array", "string", "integer", "number", "boolean", "null"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_tool_spec",
        "description": "Audit a plugin TOOL_SPEC list for completeness, uniqueness, and schema consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_spec": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tool_spec"],
        },
    },
    {
        "name": "generate_edge_cases",
        "description": "Generate deterministic valid, boundary, and invalid edge-case payloads from a tool inputSchema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_schema": {"type": "object"},
                "tool_name": {"type": "string"},
            },
            "required": ["input_schema"],
        },
    },
    {
        "name": "compute_latency_stats",
        "description": "Compute p50, p95, p99, min, max, mean, stddev, throughput, and SLA pass/fail over ms samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples_ms": {"type": "array", "items": {"type": "number"}},
                "sla_p95_ms": {"type": "number"},
                "sla_p99_ms": {"type": "number"},
            },
            "required": ["samples_ms"],
        },
    },
    {
        "name": "run_self_benchmark",
        "description": "Run an in-process dispatch benchmark against this plugin's handle_tool implementation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "iterations": {"type": "integer", "minimum": 1, "maximum": 500},
                "sla_p95_ms": {"type": "number"},
            },
        },
    },
    {
        "name": "render_scorecard",
        "description": "Combine spec validation, edge-case coverage, and latency stats into a JSON/Markdown scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugin_name": {"type": "string"},
                "tool_spec": {"type": "array", "items": {"type": "object"}},
                "samples_ms": {"type": "array", "items": {"type": "number"}},
                "error_rate": {"type": "number"},
                "sla_p95_ms": {"type": "number"},
            },
            "required": ["plugin_name", "tool_spec"],
        },
    },
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return sorted_vals[lo]
    weight = rank - lo
    return sorted_vals[lo] * (1.0 - weight) + sorted_vals[hi] * weight


def validate_tool_spec(tool_spec: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit TOOL_SPEC list for structural completeness and quality score."""
    if not isinstance(tool_spec, list):
        raise ValueError("tool_spec must be a list of tool objects")
    errors: list[str] = []
    warnings: list[str] = []
    seen_names: set[str] = set()
    score = 100

    if not tool_spec:
        errors.append("TOOL_SPEC is empty")
        score = 0

    for idx, entry in enumerate(tool_spec):
        if not isinstance(entry, dict):
            errors.append(f"[{idx}]: tool entry must be an object")
            score -= 20
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"[{idx}]: missing or invalid tool 'name'")
            score -= 20
            label = f"[{idx}]"
        else:
            label = name.strip()
            if label in seen_names:
                errors.append(f"{label}: duplicate tool name")
                score -= 20
            seen_names.add(label)

        desc = entry.get("description")
        if not isinstance(desc, str) or len(desc.strip()) < 10:
            warnings.append(f"{label}: description missing or too short (<10 chars)")
            score -= 5

        schema = entry.get("inputSchema")
        if not isinstance(schema, dict):
            errors.append(f"{label}: missing or non-object 'inputSchema'")
            score -= 20
            continue
        if schema.get("type") != "object":
            warnings.append(f"{label}: inputSchema.type should be 'object'")
            score -= 5

        props = schema.get("properties")
        if props is None:
            warnings.append(f"{label}: inputSchema omits 'properties'")
            score -= 3
            props = {}
        elif not isinstance(props, dict):
            errors.append(f"{label}: inputSchema.properties must be an object")
            score -= 10
            props = {}

        req = schema.get("required")
        if req is not None:
            if not isinstance(req, list) or not all(isinstance(k, str) for k in req):
                errors.append(f"{label}: inputSchema.required must be a list of strings")
                score -= 10
            else:
                for key in req:
                    if key not in props:
                        errors.append(f"{label}: required property '{key}' missing from properties")
                        score -= 10

        for prop_name, prop_def in props.items():
            if not isinstance(prop_def, dict):
                errors.append(f"{label}.{prop_name}: property schema must be an object")
                score -= 5
                continue
            ptype = prop_def.get("type")
            if isinstance(ptype, str) and ptype not in VALID_TYPES:
                errors.append(f"{label}.{prop_name}: invalid JSON type '{ptype}'")
                score -= 5
            if "enum" in prop_def and (not isinstance(prop_def["enum"], list) or not prop_def["enum"]):
                errors.append(f"{label}.{prop_name}: enum must be a non-empty list")
                score -= 5

    bounded_score = max(0, min(100, score))
    return {
        "valid": len(errors) == 0,
        "tool_count": len(tool_spec),
        "unique_names": sorted(seen_names),
        "score": bounded_score,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _valid_default_for_schema(prop: dict[str, Any]) -> Any:
    if "default" in prop:
        return copy.deepcopy(prop["default"])
    if isinstance(prop.get("enum"), list) and prop["enum"]:
        return copy.deepcopy(prop["enum"][0])
    ptype = prop.get("type")
    if isinstance(ptype, list) and ptype:
        ptype = ptype[0]
    if ptype == "string":
        min_len = int(prop.get("minLength", 1))
        return "a" * max(1, min_len)
    if ptype == "integer":
        return int(prop.get("minimum", 1))
    if ptype == "number":
        return float(prop.get("minimum", 1.0))
    if ptype == "boolean":
        return True
    if ptype == "array":
        item_schema = prop.get("items") if isinstance(prop.get("items"), dict) else {"type": "string"}
        return [_valid_default_for_schema(item_schema)]
    if ptype == "object":
        return {}
    return "sample"


def _wrong_type_for(prop: dict[str, Any]) -> Any:
    ptype = prop.get("type")
    if ptype in ("string", "boolean"):
        return 99999
    if ptype in ("integer", "number"):
        return "not-a-number"
    if ptype == "array":
        return "not-a-list"
    if ptype == "object":
        return "not-an-object"
    return None


def generate_edge_cases(input_schema: dict[str, Any], tool_name: str = "tool") -> dict[str, Any]:
    """Generate deterministic valid, boundary, and invalid test cases from a JSON Schema."""
    if not isinstance(input_schema, dict):
        raise ValueError("input_schema must be an object")
    props = input_schema.get("properties") if isinstance(input_schema.get("properties"), dict) else {}
    required = list(input_schema.get("required") or [])
    base_valid: dict[str, Any] = {
        key: _valid_default_for_schema(props[key])
        for key in required
        if key in props and isinstance(props[key], dict)
    }

    cases: list[dict[str, Any]] = [
        {"name": "minimal_valid", "expect_ok": True, "args": copy.deepcopy(base_valid)},
        {"name": "unexpected_extra_field", "expect_ok": True, "args": {**base_valid, "_extra_probe": "ignored"}},
    ]

    for req_key in required:
        missing = copy.deepcopy(base_valid)
        missing.pop(req_key, None)
        cases.append({"name": f"missing_required_{req_key}", "expect_ok": False, "args": missing})

    for key, prop in sorted(props.items()):
        if not isinstance(prop, dict):
            continue
        bad_type = copy.deepcopy(base_valid)
        bad_type[key] = _wrong_type_for(prop)
        cases.append({"name": f"wrong_type_{key}", "expect_ok": False, "args": bad_type})

        if prop.get("type") == "string":
            empty_case = copy.deepcopy(base_valid)
            empty_case[key] = ""
            cases.append({"name": f"empty_string_{key}", "expect_ok": True, "args": empty_case})
        elif prop.get("type") in ("integer", "number"):
            if "minimum" in prop:
                below = copy.deepcopy(base_valid)
                below[key] = prop["minimum"] - 1
                cases.append({"name": f"below_min_{key}", "expect_ok": False, "args": below})
            if "maximum" in prop:
                above = copy.deepcopy(base_valid)
                above[key] = prop["maximum"] + 1
                cases.append({"name": f"above_max_{key}", "expect_ok": False, "args": above})
        elif prop.get("type") == "array":
            empty_arr = copy.deepcopy(base_valid)
            empty_arr[key] = []
            cases.append({"name": f"empty_array_{key}", "expect_ok": True, "args": empty_arr})

        if isinstance(prop.get("enum"), list) and prop["enum"]:
            bad_enum = copy.deepcopy(base_valid)
            bad_enum[key] = "__invalid_enum_probe__"
            cases.append({"name": f"invalid_enum_{key}", "expect_ok": False, "args": bad_enum})

    return {
        "tool_name": tool_name,
        "case_count": len(cases),
        "positive_cases": sum(1 for c in cases if c["expect_ok"]),
        "negative_cases": sum(1 for c in cases if not c["expect_ok"]),
        "cases": cases,
    }


def compute_latency_stats(
    samples_ms: list[float],
    sla_p95_ms: float | None = None,
    sla_p99_ms: float | None = None,
) -> dict[str, Any]:
    """Compute latency distribution percentiles and optional SLA status."""
    if not isinstance(samples_ms, list) or not samples_ms:
        raise ValueError("samples_ms must be a non-empty list of numbers")
    vals: list[float] = []
    for item in samples_ms:
        if isinstance(item, bool) or not isinstance(item, (int, float)) or item < 0:
            raise ValueError(f"Invalid non-negative latency sample: {item!r}")
        vals.append(float(item))
    vals.sort()
    mean_ms = statistics.fmean(vals)
    stddev_ms = statistics.pstdev(vals) if len(vals) > 1 else 0.0
    p50 = _percentile(vals, 50.0)
    p95 = _percentile(vals, 95.0)
    p99 = _percentile(vals, 99.0)
    total_ms = sum(vals)
    throughput = (len(vals) / (total_ms / 1000.0)) if total_ms > 0 else 0.0

    sla_passed = True
    sla_failures: list[str] = []
    if sla_p95_ms is not None and p95 > sla_p95_ms:
        sla_passed = False
        sla_failures.append(f"p95 {p95:.3f}ms > SLA {sla_p95_ms:.3f}ms")
    if sla_p99_ms is not None and p99 > sla_p99_ms:
        sla_passed = False
        sla_failures.append(f"p99 {p99:.3f}ms > SLA {sla_p99_ms:.3f}ms")

    return {
        "count": len(vals),
        "min_ms": round(vals[0], 4),
        "max_ms": round(vals[-1], 4),
        "mean_ms": round(mean_ms, 4),
        "stddev_ms": round(stddev_ms, 4),
        "p50_ms": round(p50, 4),
        "p95_ms": round(p95, 4),
        "p99_ms": round(p99, 4),
        "throughput_ops_sec": round(throughput, 2),
        "sla_passed": sla_passed,
        "sla_failures": sla_failures,
    }


def benchmark_handler(
    handler: Callable[[str, dict[str, Any] | None], dict[str, Any]],
    calls: list[dict[str, Any]],
    iterations: int = 20,
    sla_p95_ms: float = 10.0,
) -> dict[str, Any]:
    """Measure in-process dispatch latency of a plugin handle_tool callable."""
    if not callable(handler):
        raise ValueError("handler must be callable")
    if not isinstance(calls, list) or not calls:
        raise ValueError("calls must be a non-empty list of {'tool': ..., 'args': ...}")
    if iterations < 1:
        raise ValueError("iterations must be >= 1")

    samples_ms: list[float] = []
    errors = 0
    total_calls = 0
    for _ in range(iterations):
        for spec in calls:
            tname = str(spec["tool"])
            targs = spec.get("args", {})
            t0 = time.perf_counter_ns()
            out = handler(tname, targs)
            elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
            samples_ms.append(elapsed_ms)
            total_calls += 1
            if not isinstance(out, dict) or not out.get("ok"):
                errors += 1

    stats = compute_latency_stats(samples_ms, sla_p95_ms=sla_p95_ms)
    return {
        "iterations": iterations,
        "total_calls": total_calls,
        "errors": errors,
        "error_rate": round(errors / total_calls, 4) if total_calls else 0.0,
        "stats": stats,
    }


def run_self_benchmark(iterations: int = 20, sla_p95_ms: float = 10.0) -> dict[str, Any]:
    """Benchmark this plugin's own in-process handle_tool dispatch."""
    iters = max(1, min(500, int(iterations)))
    calls = [
        {"tool": "validate_tool_spec", "args": {"tool_spec": TOOL_SPEC}},
        {"tool": "generate_edge_cases", "args": {"input_schema": TOOL_SPEC[2]["inputSchema"], "tool_name": "compute_latency_stats"}},
        {"tool": "compute_latency_stats", "args": {"samples_ms": [0.2, 0.3, 0.5, 0.4, 0.6]}},
    ]
    return benchmark_handler(handle_tool, calls, iterations=iters, sla_p95_ms=sla_p95_ms)


def render_scorecard(
    plugin_name: str,
    tool_spec: list[dict[str, Any]],
    samples_ms: list[float] | None = None,
    error_rate: float = 0.0,
    sla_p95_ms: float | None = 10.0,
) -> dict[str, Any]:
    """Build a structured JSON and Markdown scorecard for a plugin."""
    spec_report = validate_tool_spec(tool_spec)
    total_edge_cases = sum(
        generate_edge_cases(t.get("inputSchema", {}), t.get("name", "tool"))["case_count"]
        for t in tool_spec
        if isinstance(t, dict) and isinstance(t.get("inputSchema"), dict)
    )
    latency = compute_latency_stats(samples_ms, sla_p95_ms=sla_p95_ms) if samples_ms else None

    score = float(spec_report["score"]) * 0.6
    if latency is not None:
        score += 25.0 if latency["sla_passed"] else 10.0
    else:
        score += 20.0
    clamped_err = max(0.0, min(1.0, float(error_rate)))
    score += 15.0 * (1.0 - clamped_err)
    final_score = round(min(100.0, score), 1)

    if final_score >= 90:
        grade = "A"
    elif final_score >= 80:
        grade = "B"
    elif final_score >= 70:
        grade = "C"
    elif final_score >= 60:
        grade = "D"
    else:
        grade = "F"

    lines = [
        f"## Plugin Scorecard: {plugin_name}",
        f"- **Grade**: {grade} ({final_score}/100)",
        f"- **Tools**: {spec_report['tool_count']} (spec score: {spec_report['score']}/100)",
        f"- **Generated Edge Cases**: {total_edge_cases}",
        f"- **Error Rate**: {clamped_err:.2%}",
    ]
    if latency:
        lines.append(
            f"- **Latency**: p50={latency['p50_ms']}ms | p95={latency['p95_ms']}ms | p99={latency['p99_ms']}ms "
            f"(SLA: {'PASS' if latency['sla_passed'] else 'FAIL'})"
        )
    if spec_report["errors"]:
        lines.append("- **Spec Errors**: " + "; ".join(spec_report["errors"]))

    return {
        "plugin_name": plugin_name,
        "grade": grade,
        "score": final_score,
        "spec_report": spec_report,
        "edge_case_count": total_edge_cases,
        "error_rate": clamped_err,
        "latency": latency,
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_tool_spec":
            res = validate_tool_spec(args["tool_spec"])
        elif tool_name == "generate_edge_cases":
            res = generate_edge_cases(args["input_schema"], tool_name=str(args.get("tool_name", "tool")))
        elif tool_name == "compute_latency_stats":
            res = compute_latency_stats(
                args["samples_ms"],
                sla_p95_ms=args.get("sla_p95_ms"),
                sla_p99_ms=args.get("sla_p99_ms"),
            )
        elif tool_name == "run_self_benchmark":
            res = run_self_benchmark(
                iterations=int(args.get("iterations", 20)),
                sla_p95_ms=float(args.get("sla_p95_ms", 10.0)),
            )
        elif tool_name == "render_scorecard":
            res = render_scorecard(
                str(args["plugin_name"]),
                args["tool_spec"],
                samples_ms=args.get("samples_ms"),
                error_rate=float(args.get("error_rate", 0.0)),
                sla_p95_ms=args.get("sla_p95_ms", 10.0),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline plugin contract and latency benchmark suite")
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
