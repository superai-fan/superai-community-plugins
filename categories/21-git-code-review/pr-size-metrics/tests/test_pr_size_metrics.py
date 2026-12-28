"""Unit tests for pr_size_metrics."""

from __future__ import annotations

import json
import pytest

from src.pr_size_metrics import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_pr_metrics,
    estimate_reviewer_minutes,
    handle_tool_call,
    main,
    render_reviewability_report,
    score_reviewability,
)

SMALL_DIFF = """diff --git a/src/a.py b/src/a.py
@@ -1,2 +1,3 @@
 x = 1
-y = 2
+y = 3
+z = 4
"""

def _make_big_diff() -> str:
    parts = []
    for i in range(10):
        ext = "py" if i < 4 else ("ts" if i < 7 else "yaml")
        parts.append(f"diff --git a/dir{i}/file{i}.{ext} b/dir{i}/file{i}.{ext}")
        parts.append("@@ -1,2 +1,40 @@")
        parts.append("-old = 1")
        for j in range(38):
            parts.append(f"+            line_{j} = {j}")
    return "\n".join(parts)


BIG_DIFF = _make_big_diff()


def test_compute_pr_metrics_small() -> None:
    res = compute_pr_metrics(SMALL_DIFF)
    assert res["file_count"] == 1
    assert res["hunk_count"] == 1
    assert res["added_lines"] == 2
    assert res["removed_lines"] == 1
    assert res["total_changed"] == 3
    assert res["churn_ratio"] == 0.5


def test_compute_pr_metrics_detects_nesting_delta() -> None:
    res = compute_pr_metrics(BIG_DIFF)
    assert res["file_count"] == 10
    assert res["extension_count"] == 3
    assert res["nesting_delta"] > 1.0


def test_estimate_reviewer_minutes_scales_with_size() -> None:
    small = estimate_reviewer_minutes(SMALL_DIFF)
    big = estimate_reviewer_minutes(BIG_DIFF)
    assert big["estimated_minutes"] > small["estimated_minutes"]
    assert big["recommended_sessions"] >= 2


def test_score_reviewability_high_vs_low() -> None:
    small = score_reviewability(SMALL_DIFF)
    assert small["grade"] == "A"
    assert small["cognitive_load"] == "low"

    big = score_reviewability(BIG_DIFF)
    assert big["reviewability_score"] < 40.0
    assert big["cognitive_load"] == "high"
    assert len(big["notes"]) >= 3


def test_render_reviewability_report() -> None:
    rep = render_reviewability_report(BIG_DIFF)
    assert "## PR Reviewability Scorecard" in rep["markdown"]
    assert "### Advice" in rep["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compute_pr_metrics("   ")
    with pytest.raises(ValueError):
        estimate_reviewer_minutes(SMALL_DIFF, base_lines_per_min=0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_small_report_no_advice_needed() -> None:
    rep = render_reviewability_report(SMALL_DIFF)
    assert "### Advice" not in rep["markdown"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-pr-size-metrics"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("score_reviewability", {"diff_text": SMALL_DIFF})
    assert out["grade"] == "A"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
