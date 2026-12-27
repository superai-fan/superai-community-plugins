"""Tests for dag-pipeline-runner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dag_pipeline_runner as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == "superai-dag-pipeline-runner"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_validate_dag_layers() -> None:
    nodes = [
        {"id": "fetch"},
        {"id": "clean", "deps": ["fetch"]},
        {"id": "enrich", "deps": ["fetch"]},
        {"id": "publish", "deps": ["clean", "enrich"]},
    ]
    res = mod.handle_tool("validate_dag", {"nodes": nodes})
    assert res["ok"] is True
    assert res["result"]["layers"] == [["fetch"], ["clean", "enrich"], ["publish"]]


def test_validate_dag_cycle_and_missing_dep() -> None:
    cyclic = [{"id": "n1", "deps": ["n3"]}, {"id": "n2", "deps": ["n1"]}, {"id": "n3", "deps": ["n2"]}]
    res = mod.handle_tool("validate_dag", {"nodes": cyclic})
    assert res["ok"] is False
    assert "Cycle detected" in res["error"]

    missing = [{"id": "n1", "deps": ["ghost"]}]
    res2 = mod.handle_tool("validate_dag", {"nodes": missing})
    assert res2["ok"] is False
    assert "missing dependency" in res2["error"]


def test_run_dag_conditions_and_retries() -> None:
    nodes = [
        {"id": "score", "action": "math_sum", "params": {"values": [40, 50]}},
        {
            "id": "flaky",
            "deps": ["score"],
            "action": "fail_until",
            "retries": 2,
            "params": {"fail_times": 1, "value": "ok"},
            "condition": {"field": "steps.score", "op": "gte", "value": 80},
        },
        {
            "id": "low_branch",
            "deps": ["score"],
            "action": "set_value",
            "params": {"value": "skipped"},
            "condition": {"field": "steps.score", "op": "lt", "value": 50},
        },
        {
            "id": "format",
            "deps": ["flaky"],
            "action": "transform_text",
            "params": {"text": "done", "mode": "upper"},
        },
    ]
    res = mod.handle_tool("run_dag", {"nodes": nodes})
    assert res["ok"] is True
    assert res["result"]["status"] == "success"
    assert res["result"]["statuses"] == {
        "score": "success",
        "flaky": "success",
        "low_branch": "skipped",
        "format": "success",
    }
    assert res["result"]["outputs"]["format"] == "DONE"
    flaky_trace = [t for t in res["result"]["trace"] if t["id"] == "flaky"][0]
    assert flaky_trace["attempts"] == 2


def test_run_dag_stop_on_failure() -> None:
    nodes = [
        {"id": "boom", "action": "fail_until", "retries": 0, "params": {"fail_times": 5}},
        {"id": "after", "deps": ["boom"], "action": "noop"},
    ]
    res = mod.handle_tool("run_dag", {"nodes": nodes, "stop_on_failure": True})
    assert res["ok"] is True
    assert res["result"]["status"] == "failed"
    assert res["result"]["statuses"]["boom"] == "failed"
    assert res["result"]["statuses"]["after"] == "skipped"


def test_export_mermaid_chart() -> None:
    nodes = [{"id": "step-a", "label": "Fetch"}, {"id": "step-b", "deps": ["step-a"], "label": "Load"}]
    res = mod.handle_tool("export_dag_mermaid", {"nodes": nodes, "statuses": {"step-a": "success"}})
    assert res["ok"] is True
    chart = res["result"]["mermaid"]
    assert "flowchart TD" in chart
    assert 'step_a["Fetch (success)"]' in chart
    assert "step_a --> step_b" in chart


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "run_dag", "--args", "{bad"]) == 1
