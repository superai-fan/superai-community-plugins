"""Pure-stdlib Saga step ordering, side-effect, and compensation idempotency auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-saga-idemp-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_step_ordering",
        "description": "Verify canonical Saga step order (compensatable -> pivot -> retriable).",
        "input_schema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array"},
            },
        },
    },
    {
        "name": "audit_side_effects",
        "description": "Flag external side-effect steps missing idempotency keys or retry safety.",
        "input_schema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array"},
            },
        },
    },
    {
        "name": "audit_compensations",
        "description": "Audit compensating actions for coverage, idempotency, and retry flags.",
        "input_schema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array"},
            },
        },
    },
    {
        "name": "suggest_step_reorder",
        "description": "Suggest a canonical Saga ordering grouping compensatable, pivot, and retriable.",
        "input_schema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array"},
            },
        },
    },
    {
        "name": "score_saga_idempotency",
        "description": "Run combined ordering, side-effect, and compensation audit with grade.",
        "input_schema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array"},
            },
        },
    },
]

_VALID_KINDS = {"compensatable", "pivot", "retriable"}


def _validate_steps(raw_steps: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("steps must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(raw_steps):
        if not isinstance(raw, dict) or not raw.get("name"):
            raise ValueError(f"steps[{idx}] requires a non-empty name")
        name = str(raw["name"])
        if name in seen:
            raise ValueError(f"duplicate step name: {name}")
        seen.add(name)
        kind = str(raw.get("kind", "compensatable")).lower()
        if kind not in _VALID_KINDS:
            raise ValueError(f"step '{name}' kind must be one of {sorted(_VALID_KINDS)}")
        comp = raw.get("compensation")
        out.append(
            {
                "name": name,
                "kind": kind,
                "external_effect": bool(raw.get("external_effect", False)),
                "idempotency_key": bool(raw.get("idempotency_key", False)),
                "retryable": bool(raw.get("retryable", True)),
                "timeout_sec": raw.get("timeout_sec"),
                "compensation": dict(comp) if isinstance(comp, dict) else ({"name": str(comp), "idempotent": True} if comp else None),
            }
        )
    return out


def check_step_ordering(args: dict[str, Any]) -> dict[str, Any]:
    """Validate compensatable* -> pivot? -> retriable* ordering."""
    steps = _validate_steps(args.get("steps"))
    violations: list[dict[str, str]] = []
    pivot_seen = False
    pivot_count = 0
    retriable_seen = False

    for st in steps:
        kind = st["kind"]
        if kind == "pivot":
            pivot_count += 1
            if pivot_count > 1:
                violations.append({"step": st["name"], "issue": "multiple_pivots", "detail": "a Saga should have at most one pivot transaction"})
            if retriable_seen:
                violations.append({"step": st["name"], "issue": "pivot_after_retriable", "detail": "pivot placed after retriable step"})
            pivot_seen = True
        elif kind == "compensatable":
            if pivot_seen:
                violations.append({"step": st["name"], "issue": "compensatable_after_pivot", "detail": "cannot roll back compensatable step after pivot commits"})
            if retriable_seen:
                violations.append({"step": st["name"], "issue": "compensatable_after_retriable", "detail": "compensatable step should precede retriable steps"})
        elif kind == "retriable":
            retriable_seen = True

    return {
        "valid_order": len(violations) == 0,
        "pivot_count": pivot_count,
        "violation_count": len(violations),
        "violations": violations,
    }


def audit_side_effects(args: dict[str, Any]) -> dict[str, Any]:
    """Flag external side-effect steps lacking idempotency keys or timeouts."""
    steps = _validate_steps(args.get("steps"))
    issues: list[dict[str, str]] = []
    external_count = 0
    idempotent_count = 0

    for st in steps:
        if not st["external_effect"]:
            continue
        external_count += 1
        if st["idempotency_key"]:
            idempotent_count += 1
        else:
            sev = "high" if st["retryable"] else "medium"
            issues.append({"step": st["name"], "severity": sev, "issue": "missing_idempotency_key", "detail": "external side effect risks duplicate execution on retry"})
        if st["timeout_sec"] is None or float(st["timeout_sec"]) <= 0.0:
            issues.append({"step": st["name"], "severity": "low", "issue": "missing_timeout", "detail": "external call lacks explicit timeout_sec"})

    coverage = round(idempotent_count / external_count, 4) if external_count else 1.0
    return {
        "external_step_count": external_count,
        "idempotent_coverage": coverage,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_compensations(args: dict[str, Any]) -> dict[str, Any]:
    """Ensure every compensatable step has an idempotent, retry-safe compensation."""
    steps = _validate_steps(args.get("steps"))
    issues: list[dict[str, str]] = []
    comp_steps = [s for s in steps if s["kind"] == "compensatable"]
    covered = 0

    for st in comp_steps:
        comp = st["compensation"]
        if comp is None:
            issues.append({"step": st["name"], "severity": "high", "issue": "missing_compensation", "detail": "compensatable step lacks rollback handler"})
            continue
        covered += 1
        if not comp.get("idempotent", False):
            issues.append({"step": st["name"], "severity": "high", "issue": "non_idempotent_compensation", "detail": "compensating action must tolerate repeated retries"})
        if not comp.get("retryable", True):
            issues.append({"step": st["name"], "severity": "medium", "issue": "non_retryable_compensation", "detail": "non-retryable rollback risks stuck Saga"})

    coverage = round(covered / len(comp_steps), 4) if comp_steps else 1.0
    return {
        "compensatable_count": len(comp_steps),
        "compensation_coverage": coverage,
        "issue_count": len(issues),
        "issues": issues,
    }


def suggest_step_reorder(args: dict[str, Any]) -> dict[str, Any]:
    """Reorder steps into canonical compensatable -> pivot -> retriable sequence."""
    steps = _validate_steps(args.get("steps"))
    order_rank = {"compensatable": 0, "pivot": 1, "retriable": 2}
    reordered = sorted(steps, key=lambda s: order_rank[s["kind"]])
    original_names = [s["name"] for s in steps]
    suggested_names = [s["name"] for s in reordered]
    return {
        "changed": original_names != suggested_names,
        "original_order": original_names,
        "suggested_order": suggested_names,
        "rollback_sequence": [s["name"] for s in reversed(reordered) if s["kind"] == "compensatable"],
    }


def score_saga_idempotency(args: dict[str, Any]) -> dict[str, Any]:
    """Run full Saga idempotency audit and assign pass/warn/fail score."""
    ordering = check_step_ordering(args)
    effects = audit_side_effects(args)
    comps = audit_compensations(args)
    reorder = suggest_step_reorder(args)

    deductions = {"high": 25, "medium": 14, "low": 6}
    score = 100
    score -= ordering["violation_count"] * 22
    score -= sum(deductions.get(i["severity"], 10) for i in effects["issues"])
    score -= sum(deductions.get(i["severity"], 10) for i in comps["issues"])
    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "grade": grade,
        "valid_order": ordering["valid_order"],
        "idempotent_coverage": effects["idempotent_coverage"],
        "compensation_coverage": comps["compensation_coverage"],
        "ordering_violations": ordering["violations"],
        "side_effect_issues": effects["issues"],
        "compensation_issues": comps["issues"],
        "suggested_order": reorder["suggested_order"],
    }


_DISPATCH = {
    "check_step_ordering": check_step_ordering,
    "audit_side_effects": audit_side_effects,
    "audit_compensations": audit_compensations,
    "suggest_step_reorder": suggest_step_reorder,
    "score_saga_idempotency": score_saga_idempotency,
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
