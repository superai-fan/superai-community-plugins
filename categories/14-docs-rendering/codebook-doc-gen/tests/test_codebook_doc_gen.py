"""Unit tests for codebook-doc-gen plugin."""

from __future__ import annotations

import json

import pytest

from src.codebook_doc_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_pii_risks,
    handle_tool_call,
    infer_codebook,
    main,
    render_codebook_html,
    render_codebook_markdown,
)

SAMPLE_CSV = """user_id,age,score,email,phone,active,signup_date
1,25,88.5,alice@example.com,+1-555-0100,true,2026-01-10
2,32,91.0,bob@example.com,+1-555-0101,false,2026-02-14
3,40,,carol@example.com,+1-555-0102,true,2026-03-20
"""

SAMPLE_JSONL = """{"id": 1, "client_ip": "192.0.2.53", "latency": 12.5}
{"id": 2, "client_ip": "198.51.100.53", "latency": 18.0}
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-codebook-doc-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "infer_codebook",
        "detect_pii_risks",
        "render_codebook_markdown",
        "render_codebook_html",
    }


def test_infer_codebook_types_nulls_and_quantiles() -> None:
    book = infer_codebook(SAMPLE_CSV, source_format="csv", descriptions={"user_id": "Primary key"})
    assert book["row_count"] == 3
    assert book["column_count"] == 7
    by_name = {f["name"]: f for f in book["fields"]}
    assert by_name["user_id"]["type"] == "integer"
    assert by_name["score"]["type"] == "float"
    assert by_name["score"]["null_count"] == 1
    assert by_name["age"]["quantiles"]["p50"] == 32.0
    assert by_name["active"]["type"] == "boolean"
    assert by_name["signup_date"]["type"] == "date"
    assert by_name["email"]["type"] == "email"
    assert by_name["email"]["samples"][0] == "***@example.com"


def test_infer_codebook_jsonl_input() -> None:
    book = infer_codebook(SAMPLE_JSONL, source_format="jsonl")
    assert book["row_count"] == 2
    by_name = {f["name"]: f for f in book["fields"]}
    assert by_name["client_ip"]["pii_risk"] == "medium"


def test_detect_pii_risks_flags_email_and_phone() -> None:
    res = detect_pii_risks(SAMPLE_CSV, source_format="csv")
    assert res["has_high_risk"] is True
    cols = {x["column"] for x in res["flagged"]}
    assert "email" in cols
    assert "phone" in cols


def test_render_codebook_markdown() -> None:
    out = render_codebook_markdown(SAMPLE_CSV, title="Users Codebook", descriptions={"age": "Age in years"})
    md = out["markdown"]
    assert "# Users Codebook" in md
    assert "`HIGH`" in md
    assert "Age in years" in md


def test_render_codebook_html_zero_cdn_and_escaped() -> None:
    out = render_codebook_html(SAMPLE_CSV, title="Codebook <2026>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script" not in doc
    assert "Codebook &lt;2026&gt;" in doc
    assert "p-high" in doc


def test_invalid_format_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported source_format"):
        infer_codebook(SAMPLE_CSV, source_format="xml")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("detect_pii_risks", {"data": SAMPLE_CSV, "source_format": "csv"})
    assert out["flagged_count"] == 2
