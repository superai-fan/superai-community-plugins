"""MCP tool-call transcript JSON-Schema contract validator, deterministic assertion engine, and differ."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mcp-replay-assert"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_transcript_contracts",
        "description": "Validate arguments in each recorded MCP tool call against declared tool JSON Schemas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "array", "items": {"type": "object"}},
                "tool_specs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["transcript", "tool_specs"],
        },
    },
    {
        "name": "assert_transcript_expectations",
        "description": "Check deterministic assertions (must_call, forbid_call, order, max_errors, field_equals).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "array", "items": {"type": "object"}},
                "assertions": {"type": "object"},
            },
            "required": ["transcript", "assertions"],
        },
    },
    {
        "name": "diff_transcripts",
        "description": "Compare baseline and candidate MCP call transcripts for sequence and response drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array", "items": {"type": "object"}},
                "candidate": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "summarize_transcript",
        "description": "Summarize tool call histogram, error counts, and total/max latency for a transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["transcript"],
        },
    },
]


def _check_type(val: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(val, str)
    if expected == "boolean":
        return isinstance(val, bool)
    if expected == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if expected == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if expected == "array":
        return isinstance(val, list)
    if expected == "object":
        return isinstance(val, dict)
    if expected == "null":
        return val is None
    return True


def _validate_args_against_schema(args: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if not isinstance(args, dict):
        return ["arguments must be an object"]
    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    required = schema.get("required", []) if isinstance(schema.get("required"), list) else []

    for req in required:
        if req not in args:
            errs.append(f"missing required field '{req}'")
    if schema.get("additionalProperties") is False:
        for k in args:
            if k not in props:
                errs.append(f"unexpected additional field '{k}'")

    for key, val in args.items():
        if key not in props or not isinstance(props[key], dict):
            continue
        spec = props[key]
        exp_type = spec.get("type")
        if isinstance(exp_type, str) and not _check_type(val, exp_type):
            errs.append(f"field '{key}' expected {exp_type}, got {type(val).__name__}")
        elif isinstance(spec.get("enum"), list) and val not in spec["enum"]:
            errs.append(f"field '{key}' value {val!r} not in enum {spec['enum']}")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if "minimum" in spec and val < float(spec["minimum"]):
                errs.append(f"field '{key}' {val} < minimum {spec['minimum']}")
            if "maximum" in spec and val > float(spec["maximum"]):
                errs.append(f"field '{key}' {val} > maximum {spec['maximum']}")
    return errs


def validate_transcript_contracts(
    transcript: list[dict[str, Any]],
    tool_specs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate every recorded tool call against declared inputSchema definitions."""
    if not isinstance(transcript, list):
        raise ValueError("transcript must be a list")
    if not isinstance(tool_specs, list):
        raise ValueError("tool_specs must be a list")
    spec_map = {str(s.get("name", "")): s for s in tool_specs if isinstance(s, dict)}
    violations: list[dict[str, Any]] = []

    for idx, step in enumerate(transcript, start=1):
        if not isinstance(step, dict):
            violations.append({"step": idx, "tool": "", "errors": ["step must be an object"]})
            continue
        tname = str(step.get("tool", ""))
        if tname not in spec_map:
            violations.append({"step": idx, "tool": tname, "errors": [f"unknown tool '{tname}'"]})
            continue
        schema = spec_map[tname].get("inputSchema", {})
        args = step.get("arguments", step.get("args", {}))
        errs = _validate_args_against_schema(args, schema if isinstance(schema, dict) else {})
        if errs:
            violations.append({"step": idx, "tool": tname, "errors": errs})

    return {
        "plugin_id": PLUGIN_ID,
        "step_count": len(transcript),
        "violation_count": len(violations),
        "contracts_valid": len(violations) == 0,
        "violations": violations,
    }


def _resolve_dotpath(obj: Any, path: str) -> tuple[bool, Any]:
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return False, None
    return True, cur


def assert_transcript_expectations(
    transcript: list[dict[str, Any]],
    assertions: dict[str, Any],
) -> dict[str, Any]:
    """Run deterministic assertions on tool order, counts, errors, and response fields."""
    if not isinstance(transcript, list) or not isinstance(assertions, dict):
        raise ValueError("transcript must be a list and assertions must be an object")
    names = [str(s.get("tool", "")) for s in transcript if isinstance(s, dict)]
    error_count = sum(1 for s in transcript if isinstance(s, dict) and (s.get("error") or str(s.get("status", "ok")).lower() == "error"))
    checks: list[dict[str, Any]] = []

    for req_tool in assertions.get("must_call", []):
        ok = str(req_tool) in names
        checks.append({"check": f"must_call:{req_tool}", "passed": ok})
    for bad_tool in assertions.get("forbid_call", []):
        ok = str(bad_tool) not in names
        checks.append({"check": f"forbid_call:{bad_tool}", "passed": ok})
    if "max_steps" in assertions:
        ok = len(names) <= int(assertions["max_steps"])
        checks.append({"check": f"max_steps:{assertions['max_steps']}", "passed": ok})
    if "max_errors" in assertions:
        ok = error_count <= int(assertions["max_errors"])
        checks.append({"check": f"max_errors:{assertions['max_errors']}", "passed": ok})

    for pair in assertions.get("ordered_pairs", []):
        if isinstance(pair, list) and len(pair) == 2:
            first, second = str(pair[0]), str(pair[1])
            ok = (first in names and second in names and names.index(first) < names.index(second))
            checks.append({"check": f"order:{first}->{second}", "passed": ok})

    for rule in assertions.get("response_equals", []):
        if not isinstance(rule, dict):
            continue
        target_tool = str(rule.get("tool", ""))
        path = str(rule.get("path", ""))
        expected = rule.get("expected")
        matched = False
        for s in transcript:
            if isinstance(s, dict) and str(s.get("tool", "")) == target_tool:
                found, val = _resolve_dotpath(s.get("response", {}), path)
                if found and val == expected:
                    matched = True
                    break
        checks.append({"check": f"response_equals:{target_tool}.{path}", "passed": matched})

    passed_n = sum(1 for c in checks if c["passed"])
    return {
        "plugin_id": PLUGIN_ID,
        "total_checks": len(checks),
        "passed_checks": passed_n,
        "failed_checks": len(checks) - passed_n,
        "all_passed": passed_n == len(checks),
        "checks": checks,
    }


def diff_transcripts(
    baseline: list[dict[str, Any]],
    candidate: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare two MCP call transcripts step-by-step for sequence and argument drift."""
    if not isinstance(baseline, list) or not isinstance(candidate, list):
        raise ValueError("baseline and candidate must be lists")
    seq_b = [str(s.get("tool", "")) for s in baseline]
    seq_c = [str(s.get("tool", "")) for s in candidate]
    diffs: list[dict[str, Any]] = []
    max_len = max(len(baseline), len(candidate))

    for i in range(max_len):
        b = baseline[i] if i < len(baseline) else None
        c = candidate[i] if i < len(candidate) else None
        if b is None:
            diffs.append({"step": i + 1, "kind": "extra_step", "tool": c.get("tool")})
        elif c is None:
            diffs.append({"step": i + 1, "kind": "missing_step", "tool": b.get("tool")})
        elif b.get("tool") != c.get("tool"):
            diffs.append({"step": i + 1, "kind": "tool_changed", "baseline": b.get("tool"), "candidate": c.get("tool")})
        elif b.get("arguments", b.get("args")) != c.get("arguments", c.get("args")):
            diffs.append({"step": i + 1, "kind": "args_changed", "tool": b.get("tool")})
        elif b.get("response") != c.get("response"):
            diffs.append({"step": i + 1, "kind": "response_changed", "tool": b.get("tool")})

    return {
        "plugin_id": PLUGIN_ID,
        "sequence_identical": seq_b == seq_c,
        "identical": len(diffs) == 0,
        "baseline_steps": len(baseline),
        "candidate_steps": len(candidate),
        "diff_count": len(diffs),
        "diffs": diffs,
    }


def summarize_transcript(transcript: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize call counts, error rate, and latency statistics for a transcript."""
    if not isinstance(transcript, list):
        raise ValueError("transcript must be a list")
    counts = Counter(str(s.get("tool", "")) for s in transcript if isinstance(s, dict))
    errors = sum(1 for s in transcript if isinstance(s, dict) and (s.get("error") or str(s.get("status", "ok")).lower() == "error"))
    latencies = [max(0.0, float(s.get("latency_ms", 0.0))) for s in transcript if isinstance(s, dict)]
    total_ms = round(sum(latencies), 2)
    return {
        "plugin_id": PLUGIN_ID,
        "step_count": len(transcript),
        "unique_tools": len(counts),
        "tool_counts": dict(sorted(counts.items())),
        "error_count": errors,
        "error_rate": round(errors / max(1, len(transcript)), 4) if transcript else 0.0,
        "total_latency_ms": total_ms,
        "max_latency_ms": round(max(latencies), 2) if latencies else 0.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "validate_transcript_contracts":
        return validate_transcript_contracts(transcript=args["transcript"], tool_specs=args["tool_specs"])
    if name == "assert_transcript_expectations":
        return assert_transcript_expectations(transcript=args["transcript"], assertions=args["assertions"])
    if name == "diff_transcripts":
        return diff_transcripts(baseline=args["baseline"], candidate=args["candidate"])
    if name == "summarize_transcript":
        return summarize_transcript(transcript=args["transcript"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="MCP Tool Call Transcript & Contract Assert CLI")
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
