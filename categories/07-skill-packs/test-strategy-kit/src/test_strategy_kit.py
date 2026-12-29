"""Pure-stdlib release QA test-strategy planning toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-test-strategy-kit"

_TARGET_RATIOS = {"unit": 0.65, "integration": 0.20, "contract": 0.10, "e2e": 0.05}
_LEVEL_MAP = {"low": 1, "medium": 2, "high": 3, "critical": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_test_pyramid",
        "description": "Evaluate unit/integration/contract/e2e test pyramid ratios and detect inversion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "counts": {"type": "object"},
            },
            "required": ["counts"],
        },
    },
    {
        "name": "build_risk_matrix",
        "description": "Rank components by risk and map required test layers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["components"],
        },
    },
    {
        "name": "evaluate_qa_gates",
        "description": "Evaluate release QA gates (coverage, flake rate, bugs, contract/smoke tests).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "object"},
                "thresholds": {"type": "object"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "plan_test_mix",
        "description": "Recommend balanced test layer counts for a total budget and risk tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_tests": {"type": "integer"},
                "risk_tier": {"type": "string", "enum": ["low", "medium", "high"]},
            },
            "required": ["total_tests"],
        },
    },
    {
        "name": "render_test_plan",
        "description": "Render a structured Markdown release QA test-strategy plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "release": {"type": "string"},
                "counts": {"type": "object"},
                "components": {"type": "array", "items": {"type": "object"}},
                "metrics": {"type": "object"},
            },
            "required": ["release", "counts"],
        },
    },
]


def evaluate_test_pyramid(counts: dict[str, Any]) -> dict[str, Any]:
    """Evaluate unit/integration/contract/e2e test pyramid balance."""
    if not isinstance(counts, dict):
        raise ValueError("counts must be an object")
    vals = {k: max(0, int(counts.get(k, 0))) for k in _TARGET_RATIOS}
    total = sum(vals.values())
    if total == 0:
        raise ValueError("At least one test count must be > 0")
    ratios = {k: round(vals[k] / total, 3) for k in _TARGET_RATIOS}
    deviation = sum(abs(ratios[k] - _TARGET_RATIOS[k]) for k in _TARGET_RATIOS)
    score = max(0, round((1.0 - deviation / 1.5) * 100))

    if vals["e2e"] > vals["unit"]:
        shape = "inverted_ice_cream_cone"
    elif ratios["unit"] < 0.45:
        shape = "top_heavy"
    elif ratios["contract"] == 0 and total >= 20:
        shape = "missing_contract_layer"
    else:
        shape = "healthy_pyramid"

    return {
        "total_tests": total,
        "counts": vals,
        "ratios": ratios,
        "target_ratios": dict(_TARGET_RATIOS),
        "shape": shape,
        "balance_score": score,
    }


def build_risk_matrix(components: list[dict[str, Any]]) -> dict[str, Any]:
    """Map components to risk levels and recommended test types."""
    if not isinstance(components, list):
        raise ValueError("components must be a list")
    items: list[dict[str, Any]] = []
    for raw in components:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name", "component")).strip()
        imp = _LEVEL_MAP.get(str(raw.get("impact", "medium")).lower(), 2)
        lik = _LEVEL_MAP.get(str(raw.get("likelihood", "medium")).lower(), 2)
        chg = _LEVEL_MAP.get(str(raw.get("change_frequency", "medium")).lower(), 2)
        score = imp * 3 + lik * 3 + chg * 2
        if score >= 24:
            tier = "critical"
            layers = ["unit", "integration", "contract", "e2e", "load"]
        elif score >= 18:
            tier = "high"
            layers = ["unit", "integration", "contract", "e2e"]
        elif score >= 12:
            tier = "medium"
            layers = ["unit", "integration", "contract"]
        else:
            tier = "low"
            layers = ["unit"]
        items.append({"name": name, "risk_score": score, "risk_tier": tier, "recommended_layers": layers})
    items.sort(key=lambda x: (-x["risk_score"], x["name"]))
    return {"count": len(items), "matrix": items}


def evaluate_qa_gates(metrics: dict[str, Any], thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate release QA gates and emit go/conditional_go/no_go."""
    if not isinstance(metrics, dict):
        raise ValueError("metrics must be an object")
    lim = {
        "min_unit_coverage_pct": 80.0,
        "min_patch_coverage_pct": 85.0,
        "max_flake_rate_pct": 2.0,
        "max_open_sev1_bugs": 0,
    }
    if thresholds and isinstance(thresholds, dict):
        lim.update(thresholds)

    blockers: list[str] = []
    warnings: list[str] = []
    if int(metrics.get("open_sev1_bugs", 0)) > int(lim["max_open_sev1_bugs"]):
        blockers.append("open_sev1_bugs_present")
    if not metrics.get("e2e_smoke_passed", True):
        blockers.append("e2e_smoke_failed")
    if not metrics.get("contract_tests_passed", True):
        blockers.append("contract_tests_failed")
    if "unit_coverage_pct" in metrics and float(metrics["unit_coverage_pct"]) < float(lim["min_unit_coverage_pct"]):
        warnings.append("unit_coverage_below_target")
    if "patch_coverage_pct" in metrics and float(metrics["patch_coverage_pct"]) < float(lim["min_patch_coverage_pct"]):
        warnings.append("patch_coverage_below_target")
    if "flake_rate_pct" in metrics and float(metrics["flake_rate_pct"]) > float(lim["max_flake_rate_pct"]):
        warnings.append("flake_rate_above_target")

    decision = "no_go" if blockers else ("conditional_go" if warnings else "go")
    return {
        "decision": decision,
        "blockers": blockers,
        "warnings": warnings,
        "thresholds": lim,
    }


def plan_test_mix(total_tests: int, risk_tier: str = "medium") -> dict[str, Any]:
    """Recommend test counts per pyramid layer based on risk tier."""
    total = int(total_tests)
    if total < 4:
        raise ValueError("total_tests must be >= 4")
    rt = risk_tier.strip().lower()
    if rt == "high":
        ratios = {"unit": 0.55, "integration": 0.25, "contract": 0.12, "e2e": 0.08}
    elif rt == "low":
        ratios = {"unit": 0.75, "integration": 0.15, "contract": 0.07, "e2e": 0.03}
    elif rt == "medium":
        ratios = dict(_TARGET_RATIOS)
    else:
        raise ValueError("risk_tier must be low, medium, or high")

    alloc = {k: round(total * v) for k, v in ratios.items()}
    diff = total - sum(alloc.values())
    alloc["unit"] += diff
    return {"total_tests": total, "risk_tier": rt, "allocation": alloc, "ratios": ratios}


def render_test_plan(
    release: str,
    counts: dict[str, Any],
    components: list[dict[str, Any]] | None = None,
    metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a structured Markdown release QA test-strategy plan."""
    if not release.strip():
        raise ValueError("release must be non-empty")
    pyr = evaluate_test_pyramid(counts)
    matrix = build_risk_matrix(components or [])
    gates = evaluate_qa_gates(metrics or {}) if metrics is not None else None

    lines = [
        f"# QA Test Strategy Plan: `{release.strip()}`",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Total Tests | {pyr['total_tests']} |",
        f"| Pyramid Shape | `{pyr['shape']}` (score {pyr['balance_score']}/100) |",
    ]
    if gates:
        lines.append(f"| Release Gate | **`{gates['decision']}`** |")

    lines.extend(["", "## Test Pyramid Distribution", "| Layer | Count | Share | Target |", "| --- | --- | --- | --- |"])
    for layer in ("unit", "integration", "contract", "e2e"):
        lines.append(f"| `{layer}` | {pyr['counts'][layer]} | {pyr['ratios'][layer]*100:.1f}% | {_TARGET_RATIOS[layer]*100:.0f}% |")

    if matrix["matrix"]:
        lines.extend(["", "## Risk-Based Test Matrix", "| Component | Risk Tier | Recommended Layers |", "| --- | --- | --- |"])
        for row in matrix["matrix"]:
            lines.append(f"| `{row['name']}` | `{row['risk_tier']}` | {', '.join(row['recommended_layers'])} |")

    return {
        "markdown": "\n".join(lines) + "\n",
        "pyramid": pyr,
        "risk_matrix": matrix,
        "gates": gates,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "evaluate_test_pyramid":
            result = evaluate_test_pyramid(payload["counts"])
        elif name == "build_risk_matrix":
            result = build_risk_matrix(payload["components"])
        elif name == "evaluate_qa_gates":
            result = evaluate_qa_gates(payload["metrics"], payload.get("thresholds"))
        elif name == "plan_test_mix":
            result = plan_test_mix(int(payload["total_tests"]), str(payload.get("risk_tier", "medium")))
        elif name == "render_test_plan":
            result = render_test_plan(payload["release"], payload["counts"], payload.get("components"), payload.get("metrics"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Release QA test-strategy planning skill")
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
