"""Unit tests for latex-table-forge plugin."""

from __future__ import annotations

import json

import pytest

from src.latex_table_forge import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_latex_table,
    escape_latex_text,
    handle_tool_call,
    lint_latex_table,
    main,
    parse_tabular_data,
)

SAMPLE_CSV = """Model,F1_Score,Latency_ms,Note
Baseline,88.2%,12.5,Ref & Check
FastNet,90.1%,9.8,Good
ProNet,92.4%,10.4,Best #1
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-latex-table-forge"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_tabular_data",
        "escape_latex_text",
        "build_latex_table",
        "lint_latex_table",
    }


def test_escape_latex_text_and_label() -> None:
    esc = escape_latex_text("50% A&B_1 #2")
    assert esc["output"] == r"50\% A\&B\_1 \#2"

    lbl = escape_latex_text("Q4 Results (2026)!", as_label=True)
    assert lbl["output"] == "tab:q4-results-2026"


def test_parse_tabular_data_csv_json_markdown() -> None:
    c = parse_tabular_data(SAMPLE_CSV, source_format="csv")
    assert c["column_types"] == ["text", "numeric", "numeric", "text"]
    assert c["row_count"] == 3

    j = parse_tabular_data([{"k": "a", "v": 10}, {"k": "b", "v": 20}], source_format="json")
    assert j["column_types"] == ["text", "numeric"]

    md = parse_tabular_data("| Name | Score |\n| --- | --- |\n| Alpha | 95.5 |", source_format="markdown")
    assert md["column_count"] == 2
    assert md["rows"][0] == ["Alpha", "95.5"]


def test_build_latex_table_booktabs_highlight_and_escape() -> None:
    res = build_latex_table(
        SAMPLE_CSV,
        source_format="csv",
        style="booktabs",
        caption="Benchmark 100% Results",
        highlight={"F1_Score": "max", "Latency_ms": "min"},
        decimals=1,
    )
    tex = res["latex"]
    assert r"\toprule" in tex and r"\midrule" in tex and r"\bottomrule" in tex
    assert r"\textbf{92.4\%}" in tex
    assert r"\underline{90.1\%}" in tex
    assert r"\textbf{9.8}" in tex
    assert r"\underline{10.4}" in tex
    assert r"Ref \& Check" in tex
    assert r"Best \#1" in tex
    assert res["column_alignment"] == "lrrl"


def test_build_latex_table_longtable_and_tabularx() -> None:
    lt = build_latex_table(SAMPLE_CSV, style="longtable", caption="Long Results")
    assert r"\begin{longtable}" in lt["latex"]
    assert r"\endfirsthead" in lt["latex"]
    assert "longtable" in lt["required_packages"]

    tx = build_latex_table(SAMPLE_CSV, style="tabularx", caption="Wide Results")
    assert r"\begin{tabularx}{\textwidth}{Xrrl}" in tx["latex"]


def test_lint_latex_table_clean_and_issues() -> None:
    clean_tex = build_latex_table(SAMPLE_CSV, highlight={"F1_Score": "max"})["latex"]
    lint_ok = lint_latex_table(clean_tex)
    assert lint_ok["valid"] is True
    assert lint_ok["issue_count"] == 0

    bad_tex = "A & B_1 50% \\\\\nC & D & E \\\\\n\\hline"
    lint_bad = lint_latex_table(bad_tex)
    assert lint_bad["valid"] is False
    codes = {i["code"] for i in lint_bad["issues"]}
    assert "MISSING_CAPTION" in codes
    assert "UNESCAPED_PERCENT" in codes
    assert "UNESCAPED_UNDERSCORE" in codes
    assert "COLUMN_MISMATCH" in codes


def test_build_latex_table_invalid_style_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported style"):
        build_latex_table(SAMPLE_CSV, style="fancygrid")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("escape_latex_text", {"text": "A & B"})
    assert out["output"] == r"A \& B"
