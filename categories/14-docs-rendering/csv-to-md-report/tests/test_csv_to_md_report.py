"""Unit tests for csv-to-md-report plugin."""

from __future__ import annotations

import json

import pytest

from src.csv_to_md_report import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    profile_dataset,
    rank_top_n,
    render_executive_html,
    render_executive_markdown,
)

SAMPLE_CSV = """Region,Revenue,Tickets
North,100,10
South,110,12
East,105,11
West,108,9
Central,95,10
OutlierHub,500,12
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-csv-to-md-report"
    assert {t["name"] for t in TOOL_SPEC} == {
        "profile_dataset",
        "rank_top_n",
        "render_executive_markdown",
        "render_executive_html",
    }


def test_profile_dataset_stats_and_iqr_anomaly() -> None:
    prof = profile_dataset(SAMPLE_CSV, source_format="csv")
    assert prof["row_count"] == 6
    assert prof["numeric_columns"] == ["Revenue", "Tickets"]
    assert prof["anomaly_count"] == 1
    assert prof["anomalies"][0]["column"] == "Revenue"
    assert prof["anomalies"][0]["value"] == 500.0


def test_profile_dataset_json_input() -> None:
    rows = [{"team": "A", "score": 80}, {"team": "B", "score": 90}]
    prof = profile_dataset(rows, source_format="json")
    assert prof["row_count"] == 2
    assert prof["columns"][1]["mean"] == 85.0


def test_rank_top_n_and_shares() -> None:
    ranked = rank_top_n(SAMPLE_CSV, metric_column="Revenue", label_column="Region", top_n=3)
    assert ranked["top"][0]["label"] == "OutlierHub"
    assert ranked["bottom"][0]["label"] == "Central"
    assert ranked["top"][0]["share_pct"] > 40.0


def test_render_executive_markdown() -> None:
    out = render_executive_markdown(SAMPLE_CSV, title="Q4 Revenue Brief", metric_column="Revenue", label_column="Region", top_n=3)
    md = out["markdown"]
    assert "# Q4 Revenue Brief" in md
    assert "Summary Statistics" in md
    assert "OutlierHub" in md
    assert "Anomaly Alerts" in md


def test_render_executive_html_zero_cdn_and_escaped() -> None:
    csv_xss = "Region,Revenue\n<script>bad</script>,100\nSafe,200"
    out = render_executive_html(csv_xss, title="Exec <Report>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script>" not in doc
    assert "&lt;script&gt;" in doc
    assert "Exec &lt;Report&gt;" in doc


def test_rank_missing_column_raises() -> None:
    with pytest.raises(ValueError, match="not found"):
        rank_top_n(SAMPLE_CSV, metric_column="MissingCol")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("profile_dataset", {"data": SAMPLE_CSV, "source_format": "csv"})
    assert out["row_count"] == 6
