"""Pure-stdlib structured reasoning-trace step auditor."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import operator
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cot-step-verifier"

_SAFE_BINOPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_SAFE_UNARYOPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_EQUATION_RE = re.compile(r"([0-9][0-9.\s+\-*/()]{1,40}[0-9)])\s*=\s*(-?\d+(?:\.\d+)?)")
_UNIT_FAMILIES: dict[str, str] = {
    "ms": "time", "s": "time", "sec": "time", "min": "time", "hr": "time",
    "b": "size", "kb": "size", "mb": "size", "gb": "size", "tb": "size",
    "usd": "currency", "eur": "currency", "cny": "currency",
}
_UNIT_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(ms|sec|min|hr|kb|mb|gb|tb|usd|eur|cny|s|b)\b", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_trace",
        "description": "Audit structured reasoning steps for arithmetic, units, premise refs, duplicates, and conclusion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "math_tolerance": {"type": "number"},
                "require_conclusion": {"type": "boolean"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "check_equations",
        "description": "Extract and verify simple arithmetic equations from text using restricted AST math.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "tolerance": {"type": "number"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "audit_calibration",
        "description": "Compute Brier score, ECE, and overconfidence gap over (confidence, correct) items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "predictions": {"type": "array", "items": {"type": "object"}},
                "num_bins": {"type": "integer"},
            },
            "required": ["predictions"],
        },
    },
    {
        "name": "detect_circular_steps",
        "description": "Detect repeated steps and forward/cyclic premise references in a step trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
]


def _compute_ast_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _compute_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
        left = _compute_ast_node(node.left)
        right = _compute_ast_node(node.right)
        if isinstance(node.op, ast.Div) and math.isclose(right, 0.0):
            raise ValueError("division by zero")
        return float(_SAFE_BINOPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
        return float(_SAFE_UNARYOPS[type(node.op)](_compute_ast_node(node.operand)))
    raise ValueError("unsupported arithmetic expression")


def check_equations(text: str, tolerance: float = 1e-3) -> dict[str, Any]:
    """Extract and verify arithmetic equations using a restricted AST calculator."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if tolerance < 0:
        raise ValueError("tolerance must be >= 0")

    results: list[dict[str, Any]] = []
    mismatches = 0
    for match in _EQUATION_RE.finditer(text):
        lhs_raw = match.group(1).strip()
        rhs_raw = match.group(2).strip()
        # Require at least one operator on LHS to skip plain numeric assignments.
        if not any(op in lhs_raw for op in ("+", "-", "*", "/")):
            continue
        try:
            tree = ast.parse(lhs_raw, mode="eval")
            computed = _compute_ast_node(tree)
            claimed = float(rhs_raw)
        except (SyntaxError, ValueError):
            continue
        ok = abs(computed - claimed) <= tolerance
        if not ok:
            mismatches += 1
        results.append({
            "equation": f"{lhs_raw} = {rhs_raw}",
            "computed": round(computed, 4),
            "claimed": claimed,
            "valid": ok,
        })

    return {
        "equation_count": len(results),
        "mismatch_count": mismatches,
        "all_valid": mismatches == 0,
        "equations": results,
    }


def detect_circular_steps(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect duplicate/circular reasoning steps and forward/invalid premise references."""
    if not isinstance(steps, list):
        raise ValueError("steps must be a list of objects")
    seen_hashes: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    all_ids: set[str] = set()
    bad_refs: list[dict[str, str]] = []

    for idx, step in enumerate(steps):
        if isinstance(step, dict):
            all_ids.add(str(step.get("id", f"s-{idx}")))

    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            continue
        sid = str(step.get("id", f"s-{idx}"))
        text = str(step.get("text", "")).strip()
        norm_text = re.sub(r"\s+", " ", text.lower())
        if norm_text:
            h = hashlib.sha256(norm_text.encode("utf-8")).hexdigest()[:12]
            if h in seen_hashes:
                duplicates.append({"step_id": sid, "duplicate_of": seen_hashes[h]})
            else:
                seen_hashes[h] = sid

        deps = step.get("depends_on", step.get("premises", []))
        if isinstance(deps, list):
            for dep in deps:
                dep_id = str(dep)
                if dep_id == sid:
                    bad_refs.append({"step_id": sid, "ref": dep_id, "reason": "self_reference"})
                elif dep_id not in all_ids:
                    bad_refs.append({"step_id": sid, "ref": dep_id, "reason": "missing_premise"})
                elif dep_id not in seen_ids:
                    bad_refs.append({"step_id": sid, "ref": dep_id, "reason": "forward_reference"})
        seen_ids.add(sid)

    return {
        "duplicate_count": len(duplicates),
        "bad_reference_count": len(bad_refs),
        "duplicates": duplicates,
        "bad_references": bad_refs,
    }


def _check_unit_mix(text: str) -> list[str]:
    found = [m.group(1).lower() for m in _UNIT_TOKEN_RE.finditer(text)]
    families = sorted({_UNIT_FAMILIES[u] for u in found if u in _UNIT_FAMILIES})
    return families if len(families) > 1 and "=" in text else []


def verify_trace(
    steps: list[dict[str, Any]],
    math_tolerance: float = 1e-3,
    require_conclusion: bool = True,
) -> dict[str, Any]:
    """Audit a structured reasoning trace across math, units, references, and conclusions."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list of objects")

    issues: list[dict[str, str]] = []
    equation_total = 0
    equation_errors = 0
    has_conclusion = False
    unit_warnings = 0

    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            issues.append({"step_id": f"idx-{idx}", "severity": "error", "code": "invalid_step", "message": "Step must be an object."})
            continue
        sid = str(step.get("id", f"s-{idx}"))
        text = str(step.get("text", "")).strip()
        if not text:
            issues.append({"step_id": sid, "severity": "warning", "code": "empty_step", "message": "Step text is empty."})
            continue
        if step.get("is_conclusion") or re.search(r"\b(?:therefore|thus|conclusion|final answer)\b|因此|结论|最终答案", text, re.IGNORECASE):
            has_conclusion = True

        eq_res = check_equations(text, tolerance=math_tolerance)
        equation_total += eq_res["equation_count"]
        for eq in eq_res["equations"]:
            if not eq["valid"]:
                equation_errors += 1
                issues.append({
                    "step_id": sid,
                    "severity": "error",
                    "code": "arithmetic_mismatch",
                    "message": f"'{eq['equation']}' computes to {eq['computed']}, not {eq['claimed']}.",
                })

        mixed = _check_unit_mix(text)
        if mixed:
            unit_warnings += 1
            issues.append({
                "step_id": sid,
                "severity": "warning",
                "code": "mixed_unit_families",
                "message": f"Equation mixes incompatible unit families: {mixed}.",
            })

    circ = detect_circular_steps(steps)
    for dup in circ["duplicates"]:
        issues.append({
            "step_id": dup["step_id"],
            "severity": "warning",
            "code": "duplicate_step",
            "message": f"Duplicates earlier step '{dup['duplicate_of']}'.",
        })
    for ref in circ["bad_references"]:
        issues.append({
            "step_id": ref["step_id"],
            "severity": "error",
            "code": ref["reason"],
            "message": f"Invalid premise reference '{ref['ref']}' ({ref['reason']}).",
        })

    if require_conclusion and not has_conclusion:
        issues.append({"step_id": "*", "severity": "warning", "code": "missing_conclusion", "message": "Trace has no explicit conclusion step."})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "step_count": len(steps),
        "equation_count": equation_total,
        "arithmetic_errors": equation_errors,
        "unit_warnings": unit_warnings,
        "has_conclusion": has_conclusion,
        "duplicate_count": circ["duplicate_count"],
        "bad_reference_count": circ["bad_reference_count"],
        "error_count": err_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_calibration(predictions: list[dict[str, Any]], num_bins: int = 5) -> dict[str, Any]:
    """Compute Brier score, ECE, and overconfidence gap over (confidence, correct) records."""
    if not isinstance(predictions, list) or not predictions:
        raise ValueError("predictions must be a non-empty list")
    if num_bins < 2 or num_bins > 20:
        raise ValueError("num_bins must be in [2, 20]")

    pairs: list[tuple[float, float]] = []
    for idx, p in enumerate(predictions):
        if not isinstance(p, dict):
            raise ValueError(f"prediction[{idx}] must be an object")
        conf = float(p["confidence"])
        if not (0.0 <= conf <= 1.0):
            raise ValueError(f"prediction[{idx}].confidence must be in [0, 1]")
        corr = 1.0 if bool(p["correct"]) else 0.0
        pairs.append((conf, corr))

    n = len(pairs)
    brier = sum((c - y) ** 2 for c, y in pairs) / n
    mean_conf = sum(c for c, _ in pairs) / n
    accuracy = sum(y for _, y in pairs) / n
    bins: list[dict[str, Any]] = []
    ece = 0.0

    for b_idx in range(num_bins):
        lo = b_idx / num_bins
        hi = (b_idx + 1) / num_bins
        bucket = [(c, y) for c, y in pairs if (lo <= c < hi) or (b_idx == num_bins - 1 and math.isclose(c, 1.0))]
        if not bucket:
            continue
        bc = sum(c for c, _ in bucket) / len(bucket)
        by = sum(y for _, y in bucket) / len(bucket)
        gap = abs(bc - by)
        ece += (len(bucket) / n) * gap
        bins.append({
            "bin": f"[{lo:.2f},{hi:.2f}]",
            "count": len(bucket),
            "avg_confidence": round(bc, 4),
            "accuracy": round(by, 4),
            "gap": round(gap, 4),
        })

    return {
        "count": n,
        "accuracy": round(accuracy, 4),
        "mean_confidence": round(mean_conf, 4),
        "overconfidence_gap": round(mean_conf - accuracy, 4),
        "brier_score": round(brier, 4),
        "ece": round(ece, 4),
        "bins": bins,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "verify_trace":
            result = verify_trace(
                steps=args["steps"],
                math_tolerance=float(args.get("math_tolerance", 1e-3)),
                require_conclusion=bool(args.get("require_conclusion", True)),
            )
        elif tool_name == "check_equations":
            result = check_equations(args["text"], tolerance=float(args.get("tolerance", 1e-3)))
        elif tool_name == "audit_calibration":
            result = audit_calibration(args["predictions"], num_bins=int(args.get("num_bins", 5)))
        elif tool_name == "detect_circular_steps":
            result = detect_circular_steps(args["steps"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Structured reasoning-trace step auditor")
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
