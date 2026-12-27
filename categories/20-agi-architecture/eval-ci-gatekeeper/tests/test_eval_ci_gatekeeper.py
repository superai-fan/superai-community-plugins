"""Unit tests for eval-ci-gatekeeper plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_slices,
    handle_tool_call,
    render_ci_report_md,
    run_release_gate,
    validate_gate_policy,
)
from src.eval_ci_gatekeeper import main


def _rules() -> list[dict]:
    return [
        {"metric": "accuracy", "direction": "higher_is_better", "max_drop": 0.02, "min_floor": 0.8, "severity": "block"},
        {"metric": "latency_ms", "direction": "lower_is_better", "max_increase": 50.0, "severity": "warn"},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-eval-ci-gatekeeper"
    assert {t["name"] for t in TOOL_SPEC} == {
        "run_release_gate",
        "compare_slices",
        "validate_gate_policy",
        "render_ci_report_md",
    }


def test_run_release_gate_pass_warn_block():
    p = run_release_gate({"accuracy": 0.90, "latency_ms": 200}, {"accuracy": 0.91, "latency_ms": 210}, _rules())
    assert p["verdict"] == "pass"
    assert p["release_approved"] is True

    w = run_release_gate({"accuracy": 0.90, "latency_ms": 200}, {"accuracy": 0.89, "latency_ms": 300}, _rules())
    assert w["verdict"] == "warn"
    assert w["release_approved"] is True

    b = run_release_gate({"accuracy": 0.90, "latency_ms": 200}, {"accuracy": 0.84, "latency_ms": 200}, _rules())
    assert b["verdict"] == "block"
    assert b["release_approved"] is False


def test_compare_slices_spots_hidden_regression():
    base_s = {"english": {"accuracy": 0.9}, "cjk": {"accuracy": 0.9}}
    cand_s = {"english": {"accuracy": 0.95}, "cjk": {"accuracy": 0.82}}
    res = compare_slices(base_s, cand_s, regression_threshold=0.03)
    assert res["regressed_slices"] == ["cjk"]


def test_validate_gate_policy_errors():
    bad = validate_gate_policy([{"metric": "acc", "direction": "sideways", "max_drop": -0.1}])
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "INVALID_DIRECTION" in codes
    assert "NEGATIVE_TOLERANCE" in codes


def test_render_ci_report_md():
    gate = run_release_gate(
        {"accuracy": 0.9, "latency_ms": 200},
        {"accuracy": 0.85, "latency_ms": 220},
        _rules(),
        baseline_slices={"cjk": {"accuracy": 0.9}},
        candidate_slices={"cjk": {"accuracy": 0.8}},
    )
    md = render_ci_report_md(gate)
    assert "**BLOCK**" in md["markdown"]
    assert "Regressed slices: cjk" in md["markdown"]


def test_missing_metric_blocks_release():
    res = run_release_gate({"accuracy": 0.9}, {}, _rules())
    assert res["verdict"] == "block"


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        validate_gate_policy([])
    res = handle_tool_call("validate_gate_policy", {"rules": _rules()})
    assert res["valid"] is True


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"baseline": {"accuracy": 0.9, "latency_ms": 200}, "candidate": {"accuracy": 0.91, "latency_ms": 200}, "rules": _rules()})
    assert main(["--tool", "run_release_gate", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "pass"
