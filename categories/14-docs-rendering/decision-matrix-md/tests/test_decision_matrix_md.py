"""Unit tests for decision-matrix-md plugin."""

from __future__ import annotations

import json

import pytest

from src.decision_matrix_md import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_decision_html,
    render_decision_markdown,
    run_sensitivity_check,
    score_decision_matrix,
)

CRITERIA = [
    {"name": "Cost", "weight": 4},
    {"name": "Performance", "weight": 4},
    {"name": "Ops Simplicity", "weight": 2},
]

OPTIONS = [
    {"name": "Option A", "scores": {"Cost": 5, "Performance": 3, "Ops Simplicity": 4}},
    {"name": "Option B", "scores": {"Cost": 2, "Performance": 5, "Ops Simplicity": 2}},
    {"name": "Option C <beta>", "scores": {"Cost": 4, "Performance": 4, "Ops Simplicity": 5}},
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-decision-matrix-md"
    assert {t["name"] for t in TOOL_SPEC} == {
        "score_decision_matrix",
        "run_sensitivity_check",
        "render_decision_markdown",
        "render_decision_html",
    }


def test_score_decision_matrix_ranking() -> None:
    res = score_decision_matrix(CRITERIA, OPTIONS, max_score=5.0)
    assert res["winner"] == "Option C <beta>"
    assert res["ranked_options"][0]["total_score"] == 84.0
    assert res["criteria"][0]["weight_pct"] == 40.0


def test_score_decision_matrix_invalid_score_raises() -> None:
    with pytest.raises(ValueError, match="out of range"):
        score_decision_matrix(CRITERIA, [{"name": "Bad", "scores": {"Cost": 7}}], max_score=5.0)


def test_run_sensitivity_check_stable_and_fragile() -> None:
    stable = run_sensitivity_check(CRITERIA, OPTIONS, perturbation=0.2)
    assert stable["stable"] is True
    assert stable["stability_pct"] == 100.0

    close_opts = [
        {"name": "Alpha", "scores": {"Cost": 5, "Performance": 3}},
        {"name": "Beta", "scores": {"Cost": 3, "Performance": 5}},
    ]
    fragile = run_sensitivity_check([{"name": "Cost", "weight": 51}, {"name": "Performance", "weight": 49}], close_opts, perturbation=0.3)
    assert fragile["stable"] is False
    assert len(fragile["flips"]) >= 1


def test_render_decision_markdown() -> None:
    out = render_decision_markdown(CRITERIA, OPTIONS, title="DB Selection")
    md = out["markdown"]
    assert "# DB Selection" in md
    assert "**Winner:** `Option C <beta>`" in md
    assert "#1" in md


def test_render_decision_html_zero_cdn_and_escaped() -> None:
    out = render_decision_html(CRITERIA, OPTIONS, title="Queue <Trade-off>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script" not in doc
    assert "Option C &lt;beta&gt;" in doc
    assert "Queue &lt;Trade-off&gt;" in doc


def test_invalid_perturbation_raises() -> None:
    with pytest.raises(ValueError, match="perturbation"):
        run_sensitivity_check(CRITERIA, OPTIONS, perturbation=1.2)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("score_decision_matrix", {"criteria": CRITERIA, "options": OPTIONS})
    assert out["winner"] == "Option C <beta>"
