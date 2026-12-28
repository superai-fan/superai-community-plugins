"""Offline structured LLM output failure-class tracker."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-json-repair-diff"

_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")
_SINGLE_QUOTE_RE = re.compile(r"(?<!\\)'([^'\\]*(?:\\.[^'\\]*)*)'")
_UNQUOTED_KEY_RE = re.compile(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*:)")
_PYTHON_LITERAL_RE = re.compile(r"\b(True|False|None)\b")

_REMEDIATION_HINTS: dict[str, dict[str, str]] = {
    "markdown_fence": {
        "owner": "prompt_or_parser",
        "action": "Instruct model to emit raw JSON without code fences and strip fences before parsing.",
    },
    "prose_wrapper": {
        "owner": "prompt",
        "action": "Enable strict JSON mode or add a negative instruction forbidding preamble/trailing prose.",
    },
    "truncated_json": {
        "owner": "decoder",
        "action": "Increase max_tokens budget or tighten response schema to avoid hitting output limits.",
    },
    "trailing_comma": {
        "owner": "parser",
        "action": "Enable trailing-comma stripping in repair middleware and include valid few-shot examples.",
    },
    "single_quotes": {
        "owner": "prompt",
        "action": "Reinforce RFC 8259 double-quote rule in system instructions and grammar constraints.",
    },
    "unquoted_keys": {
        "owner": "prompt_or_grammar",
        "action": "Switch to constrained JSON Schema decoding to prevent JS-style unquoted keys.",
    },
    "python_literals": {
        "owner": "prompt",
        "action": "Clarify lowercase true/false/null literals instead of Python-style booleans/None.",
    },
    "type_mismatch": {
        "owner": "schema_or_prompt",
        "action": "Document exact primitive types and add type-coercion validation at the tool boundary.",
    },
    "missing_required": {
        "owner": "schema",
        "action": "Audit required fields and provide explicit default rules or few-shot examples.",
    },
    "syntax_other": {
        "owner": "parser",
        "action": "Inspect raw error excerpts for control chars, unescaped quotes, or malformed numbers.",
    },
}

_SCHEMA_CHECKERS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_failure",
        "description": "Classify one raw LLM output into malformed JSON failure classes and schema errors.",
        "inputSchema": {
            "type": "object",
            "required": ["raw_text"],
            "properties": {
                "raw_text": {"type": "string"},
                "expected_schema": {"type": "object"},
            },
        },
    },
    {
        "name": "summarize_failures",
        "description": "Aggregate failure classes and valid-output rate across a batch of LLM outputs.",
        "inputSchema": {
            "type": "object",
            "required": ["samples"],
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "expected_schema": {"type": "object"},
            },
        },
    },
    {
        "name": "compare_revisions",
        "description": "Diff failure-class rates between baseline and candidate model revisions.",
        "inputSchema": {
            "type": "object",
            "required": ["baseline_samples", "candidate_samples"],
            "properties": {
                "baseline_samples": {"type": "array", "items": {"type": "object"}},
                "candidate_samples": {"type": "array", "items": {"type": "object"}},
                "expected_schema": {"type": "object"},
                "regression_threshold": {"type": "number", "default": 0.05},
            },
        },
    },
    {
        "name": "build_remediation_plan",
        "description": "Build a prioritized remediation plan from classified samples or summary counts.",
        "inputSchema": {
            "type": "object",
            "required": ["samples"],
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "expected_schema": {"type": "object"},
                "top_k": {"type": "integer", "default": 5},
            },
        },
    },
]


def _check_balanced(text: str) -> bool:
    stack: list[str] = []
    in_str = False
    quote_char = ""
    escaped = False
    for ch in text:
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote_char:
                in_str = False
            continue
        if ch in ('"', "'"):
            in_str = True
            quote_char = ch
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            if not stack:
                return False
            opener = stack.pop()
            if (opener == "{" and ch != "}") or (opener == "[" and ch != "]"):
                return False
    return not stack and not in_str


def _check_flat_schema(obj: Any, schema: dict[str, Any] | None) -> list[str]:
    if not schema or not isinstance(schema, dict):
        return []
    classes: list[str] = []
    expected_root = schema.get("type")
    if expected_root in _SCHEMA_CHECKERS and not _SCHEMA_CHECKERS[expected_root](obj):
        classes.append("type_mismatch")
        return classes
    if not isinstance(obj, dict):
        return classes
    for key in schema.get("required", []):
        if key not in obj or obj[key] is None:
            if "missing_required" not in classes:
                classes.append("missing_required")
    props = schema.get("properties", {})
    if isinstance(props, dict):
        for key, prop_spec in props.items():
            if key not in obj:
                continue
            type_name = prop_spec.get("type") if isinstance(prop_spec, dict) else prop_spec
            checker = _SCHEMA_CHECKERS.get(str(type_name))
            if checker is not None and not checker(obj[key]):
                if "type_mismatch" not in classes:
                    classes.append("type_mismatch")
    return classes


def _classify_one(raw_text: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(raw_text, str):
        raise ValueError("'raw_text' must be a string.")
    stripped = raw_text.strip()
    if not stripped:
        return {"valid": False, "strict_json": False, "classes": ["truncated_json"], "error": "Empty output."}

    try:
        parsed = json.loads(stripped)
        schema_classes = _check_flat_schema(parsed, schema)
        return {
            "valid": len(schema_classes) == 0,
            "strict_json": True,
            "classes": schema_classes,
            "error": None if not schema_classes else "Schema validation failed.",
        }
    except json.JSONDecodeError as exc:
        err_msg = f"{exc.msg} (line {exc.lineno}, col {exc.colno})"

    classes: list[str] = []
    body = stripped
    fence_match = _FENCE_RE.search(stripped)
    if fence_match:
        classes.append("markdown_fence")
        body = fence_match.group(1).strip()
    elif stripped.startswith("```"):
        classes.append("markdown_fence")
        classes.append("truncated_json")
        body = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE).strip()

    first_brace = min((p for p in (body.find("{"), body.find("[")) if p >= 0), default=-1)
    last_brace = max(body.rfind("}"), body.rfind("]"))
    if "markdown_fence" not in classes and first_brace > 0:
        classes.append("prose_wrapper")
    if first_brace >= 0 and last_brace > first_brace and last_brace < len(body) - 1:
        if "prose_wrapper" not in classes:
            classes.append("prose_wrapper")
    candidate = body[first_brace : last_brace + 1] if first_brace >= 0 and last_brace > first_brace else body

    if not _check_balanced(body):
        if "truncated_json" not in classes:
            classes.append("truncated_json")
    if _TRAILING_COMMA_RE.search(candidate):
        classes.append("trailing_comma")
    if _SINGLE_QUOTE_RE.search(candidate):
        classes.append("single_quotes")
    if _UNQUOTED_KEY_RE.search(candidate):
        classes.append("unquoted_keys")
    if _PYTHON_LITERAL_RE.search(candidate):
        classes.append("python_literals")

    # Best-effort parse after light normalization to catch type/required issues too
    repaired = _TRAILING_COMMA_RE.sub(r"\1", candidate)
    repaired = _UNQUOTED_KEY_RE.sub(r'\1"\2"\3', repaired)
    repaired = _SINGLE_QUOTE_RE.sub(r'"\1"', repaired)
    repaired = re.sub(r"\bTrue\b", "true", repaired)
    repaired = re.sub(r"\bFalse\b", "false", repaired)
    repaired = re.sub(r"\bNone\b", "null", repaired)
    try:
        obj = json.loads(repaired)
        for cls in _check_flat_schema(obj, schema):
            if cls not in classes:
                classes.append(cls)
    except json.JSONDecodeError:
        if not classes:
            classes.append("syntax_other")

    return {"valid": False, "strict_json": False, "classes": classes, "error": err_msg}


def _summarize(samples: Any, schema: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(samples, list) or not samples:
        raise ValueError("'samples' must be a non-empty array.")
    counts: Counter[str] = Counter()
    valid_count = 0
    strict_count = 0
    records: list[dict[str, Any]] = []

    for idx, item in enumerate(samples):
        if isinstance(item, str):
            raw = item
            sample_id = f"sample_{idx}"
        elif isinstance(item, dict) and isinstance(item.get("raw_text"), str):
            raw = item["raw_text"]
            sample_id = str(item.get("id", f"sample_{idx}"))
        else:
            raise ValueError(f"Sample at index {idx} must be a string or object with 'raw_text'.")
        res = _classify_one(raw, schema)
        if res["valid"]:
            valid_count += 1
        if res["strict_json"]:
            strict_count += 1
        counts.update(res["classes"])
        records.append({"id": sample_id, **res})

    total = len(samples)
    rates = {cls: round(cnt / total, 4) for cls, cnt in counts.most_common()}
    dominant = counts.most_common(1)[0][0] if counts else "none"
    return {
        "total_samples": total,
        "valid_count": valid_count,
        "strict_json_count": strict_count,
        "valid_rate": round(valid_count / total, 4),
        "failure_rate": round((total - valid_count) / total, 4),
        "dominant_class": dominant,
        "class_counts": dict(counts.most_common()),
        "class_rates": rates,
        "records": records,
    }


def _tool_classify_failure(args: dict[str, Any]) -> dict[str, Any]:
    return _classify_one(args.get("raw_text"), args.get("expected_schema"))


def _tool_summarize_failures(args: dict[str, Any]) -> dict[str, Any]:
    return _summarize(args.get("samples"), args.get("expected_schema"))


def _tool_compare_revisions(args: dict[str, Any]) -> dict[str, Any]:
    schema = args.get("expected_schema")
    threshold = float(args.get("regression_threshold", 0.05))
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("regression_threshold must be within [0, 1].")

    base = _summarize(args.get("baseline_samples"), schema)
    cand = _summarize(args.get("candidate_samples"), schema)
    all_classes = sorted(set(base["class_rates"].keys()) | set(cand["class_rates"].keys()))

    deltas: dict[str, dict[str, Any]] = {}
    regressions: list[str] = []
    improvements: list[str] = []
    for cls in all_classes:
        b_rate = base["class_rates"].get(cls, 0.0)
        c_rate = cand["class_rates"].get(cls, 0.0)
        delta = round(c_rate - b_rate, 4)
        status = "stable"
        if delta >= threshold:
            status = "regressed"
            regressions.append(cls)
        elif delta <= -threshold:
            status = "improved"
            improvements.append(cls)
        deltas[cls] = {"baseline_rate": b_rate, "candidate_rate": c_rate, "delta": delta, "status": status}

    valid_delta = round(cand["valid_rate"] - base["valid_rate"], 4)
    if valid_delta <= -threshold or (regressions and not improvements):
        verdict = "regressed"
    elif valid_delta >= threshold or (improvements and not regressions):
        verdict = "improved"
    else:
        verdict = "neutral"

    return {
        "verdict": verdict,
        "baseline_valid_rate": base["valid_rate"],
        "candidate_valid_rate": cand["valid_rate"],
        "valid_rate_delta": valid_delta,
        "regressions": regressions,
        "improvements": improvements,
        "class_deltas": deltas,
    }


def _tool_build_remediation_plan(args: dict[str, Any]) -> dict[str, Any]:
    summary = _summarize(args.get("samples"), args.get("expected_schema"))
    top_k = max(1, int(args.get("top_k", 5)))
    items: list[dict[str, Any]] = []
    for rank, (cls, count) in enumerate(list(summary["class_counts"].items())[:top_k], start=1):
        guide = _REMEDIATION_HINTS.get(cls, _REMEDIATION_HINTS["syntax_other"])
        items.append(
            {
                "priority": rank,
                "failure_class": cls,
                "count": count,
                "rate": summary["class_rates"][cls],
                "owner": guide["owner"],
                "action": guide["action"],
            }
        )
    return {
        "total_samples": summary["total_samples"],
        "valid_rate": summary["valid_rate"],
        "plan_count": len(items),
        "plan": items,
    }


_DISPATCH = {
    "classify_failure": _tool_classify_failure,
    "summarize_failures": _tool_summarize_failures,
    "compare_revisions": _tool_compare_revisions,
    "build_remediation_plan": _tool_build_remediation_plan,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="JSON Repair Diff Tracker CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
