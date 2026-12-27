"""Unit tests for diff_risk_scorer."""

from __future__ import annotations

import json
import pytest

from src.diff_risk_scorer import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_scatter_entropy,
    handle_tool_call,
    main,
    recommend_mitigations,
    render_risk_badge_report,
    score_change_risk,
)

LOW_RISK_FILES = [
    {"path": "docs/guide.md", "added": 12, "removed": 3},
]

HIGH_RISK_FILES = [
    {"path": "src/auth/tokens.py", "added": 90, "removed": 60},
    {"path": "db/migrations/009.sql", "added": 40, "removed": 10},
    {"path": "infra/routing.yaml", "added": 30, "removed": 20},
    {"path": "billing/invoice.py", "added": 50, "removed": 30},
]


def test_score_change_risk_low_for_docs() -> None:
    res = score_change_risk(LOW_RISK_FILES)
    assert res["risk_tier"] == "low"
    assert res["risk_score"] < 30.0
    assert res["factors"]["missing_tests"] == 0.0


def test_score_change_risk_critical_for_scattered_sensitive() -> None:
    res = score_change_risk(HIGH_RISK_FILES, hotspots=["src/auth/tokens.py"])
    assert res["risk_tier"] in {"high", "critical"}
    assert res["risk_score"] >= 70.0
    assert res["hotspot_hits"] == ["src/auth/tokens.py"]
    assert res["factors"]["missing_tests"] > 0


def test_compute_scatter_entropy_single_vs_multi_dir() -> None:
    single = compute_scatter_entropy(LOW_RISK_FILES)
    assert single["directory_count"] == 1
    assert single["entropy_bits"] == 0.0

    multi = compute_scatter_entropy(HIGH_RISK_FILES)
    assert multi["directory_count"] == 4
    assert multi["normalized_entropy"] > 0.7


def test_recommend_mitigations_high_vs_low() -> None:
    low = recommend_mitigations(LOW_RISK_FILES)
    assert low["recommended_min_reviewers"] == 1

    high = recommend_mitigations(HIGH_RISK_FILES, hotspots=["src/auth/tokens.py"])
    assert high["recommended_min_reviewers"] == 2
    assert len(high["mitigations"]) >= 3


def test_render_risk_badge_report() -> None:
    res = render_risk_badge_report(HIGH_RISK_FILES, pr_title="refactor: auth+billing")
    assert "## Change-Risk Scorecard: refactor: auth+billing" in res["markdown"]
    assert "Factor Breakdown" in res["markdown"]
    assert "Recommended Mitigations" in res["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        score_change_risk([])
    with pytest.raises(ValueError):
        score_change_risk([{"path": ""}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_paired_tests_eliminate_missing_test_penalty() -> None:
    files = [
        {"path": "src/util.py", "added": 40, "removed": 0},
        {"path": "tests/test_util.py", "added": 30, "removed": 0},
    ]
    res = score_change_risk(files)
    assert res["factors"]["missing_tests"] == 0.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-diff-risk-scorer"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("score_change_risk", {"files": LOW_RISK_FILES})
    assert out["risk_tier"] == "low"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
