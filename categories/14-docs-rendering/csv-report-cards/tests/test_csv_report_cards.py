"""Unit tests for csv-report-cards plugin."""

from __future__ import annotations

import json

import pytest

from src.csv_report_cards import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    parse_tabular_records,
    render_report_cards_html,
    render_report_cards_markdown,
    summarize_card_kpis,
)

SAMPLE_CSV = """name,team,status,score,notes
Alpha <1>,Core,ok,95,On track
Beta,Core,blocked,60,Waiting review
Gamma,Docs,active,88,Draft ready
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-csv-report-cards"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_tabular_records",
        "render_report_cards_html",
        "render_report_cards_markdown",
        "summarize_card_kpis",
    }


def test_parse_tabular_records_csv() -> None:
    res = parse_tabular_records(csv_text=SAMPLE_CSV)
    assert res["row_count"] == 3
    assert res["numeric_columns"] == ["score"]


def test_render_report_cards_html_escaped_zero_cdn() -> None:
    out = render_report_cards_html(
        csv_text=SAMPLE_CSV,
        title="Weekly & Status",
        title_field="name",
        status_field="status",
        group_field="team",
        kpi_fields=["score"],
        theme="dark",
    )
    assert out["card_count"] == 3
    assert out["group_count"] == 2
    assert "Weekly &amp; Status" in out["html"]
    assert "Alpha &lt;1&gt;" in out["html"]
    assert "@media print" in out["html"]
    assert "<script" not in out["html"].lower()
    assert "https://" not in out["html"]


def test_render_report_cards_markdown() -> None:
    out = render_report_cards_markdown(
        csv_text=SAMPLE_CSV,
        title="Sprint Cards",
        title_field="name",
        group_field="team",
    )
    assert "# Sprint Cards" in out["markdown"]
    assert "## Core (2)" in out["markdown"]
    assert "**Beta**" in out["markdown"]


def test_summarize_card_kpis() -> None:
    out = summarize_card_kpis(csv_text=SAMPLE_CSV, group_field="team")
    assert out["row_count"] == 3
    assert out["groups"] == {"Core": 2, "Docs": 1}
    assert out["kpis"]["score"]["sum"] == 243.0
    assert out["kpis"]["score"]["min"] == 60.0
    assert out["kpis"]["score"]["max"] == 95.0


def test_json_records_input_and_empty() -> None:
    out = render_report_cards_html(records=[{"item": "A", "qty": 4}], kpi_fields=["qty"])
    assert out["card_count"] == 1
    empty = render_report_cards_html(csv_text="")
    assert empty["card_count"] == 0
    assert "No records provided." in empty["html"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="Provide either"):
        parse_tabular_records()
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_report_cards_html(csv_text=SAMPLE_CSV, theme="retro")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("summarize_card_kpis", {"csv_text": SAMPLE_CSV})
    assert res["row_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
