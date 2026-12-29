"""Tests for workflow-lint-check plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import workflow_lint_check as mod

_SHA = "0123456789abcdef0123456789abcdef01234567"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-workflow-lint-check"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_check_graph_reachability_cycles_and_unreachable() -> None:
    steps = [
        {"id": "start"},
        {"id": "orphan"},
        {"id": "c1", "needs": ["c2"]},
        {"id": "c2", "needs": ["c1"]},
    ]
    res = mod.check_graph_reachability(steps, entry_points=["start"])
    assert set(res["cycle_nodes"]) == {"c1", "c2"}
    assert "orphan" in res["unreachable_steps"]


def test_check_graph_reachability_duplicates_and_missing() -> None:
    steps = [{"id": "a"}, {"id": "a"}, {"id": "b", "needs": ["ghost"]}]
    res = mod.check_graph_reachability(steps)
    assert res["duplicate_ids"] == ["a"]
    assert res["unknown_needs"] == [{"step": "b", "missing_dep": "ghost"}]


def test_audit_action_pinning() -> None:
    steps = [
        {"id": "s1", "uses": f"org/check@{_SHA}"},
        {"id": "s2", "uses": "org/build@v2"},
        {"id": "s3", "uses": "org/deploy@main"},
        {"id": "s4", "uses": "./local/step"},
    ]
    res = mod.audit_action_pinning(steps)
    assert res["pinned_sha_count"] == 1
    assert res["floating_tag_count"] == 1
    assert res["mutable_ref_count"] == 1
    assert res["all_pinned"] is False


def test_check_io_contracts_flags_undefined_and_unused() -> None:
    wf = {
        "name": "io",
        "inputs": {"env": "prod", "unused_in": "x"},
        "steps": [
            {"id": "prep", "outputs": {"artifact": "ok", "dead_out": "y"}, "arg": "${{ inputs.env }}"},
            {"id": "run", "arg": "${{ inputs.missing }} ${{ steps.prep.outputs.artifact }} ${{ steps.prep.outputs.nope }}"},
        ],
    }
    res = mod.check_io_contracts(wf)
    assert res["valid"] is False
    assert res["undefined_inputs"] == ["missing"]
    assert res["unused_inputs"] == ["unused_in"]
    assert res["undefined_outputs"] == ["prep.nope"]
    assert res["unused_outputs"] == ["prep.dead_out"]


def test_lint_workflow_bad_and_clean() -> None:
    bad = {
        "name": "risky",
        "steps": [
            {"id": "a", "uses": "org/tool@main", "retries": 9},
            {"id": "b", "needs": ["c"]},
            {"id": "c", "needs": ["b"]},
        ],
    }
    rep = mod.lint_workflow(bad)
    assert rep["verdict"] == "fail"
    codes = {f["code"] for f in rep["findings"]}
    assert {"unpinned_mutable_ref", "missing_timeout", "unsafe_retry_cap", "circular_dependency"}.issubset(codes)

    clean = {
        "name": "clean",
        "concurrency": {"group": "ci"},
        "inputs": {"target": "all"},
        "steps": [
            {"id": "lint", "timeout_minutes": 10, "retries": 1, "uses": f"org/lint@{_SHA}", "arg": "${{ inputs.target }}"},
        ],
    }
    ok = mod.lint_workflow(clean)
    assert ok["verdict"] == "pass"
    assert ok["score"] == 100


def test_score_ci_readiness_dimensions() -> None:
    wf = {
        "name": "ci",
        "concurrency": {"group": "g"},
        "steps": [{"id": "s1", "timeout_minutes": 5, "uses": f"org/a@{_SHA}"}],
    }
    sc = mod.score_ci_readiness(wf)
    assert sc["overall_score"] == 100.0
    assert sc["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("lint_workflow", {"workflow": {}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"workflow": {"name": "w", "steps": [{"id": "s1", "timeout_minutes": 5}]}})
    assert mod.main(["--tool", "score_ci_readiness", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "lint_workflow", "--args", "{bad"]) == 2
