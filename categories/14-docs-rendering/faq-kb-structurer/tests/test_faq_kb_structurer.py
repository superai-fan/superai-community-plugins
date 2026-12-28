"""Unit tests for faq-kb-structurer plugin."""

from __future__ import annotations

import json

import pytest

from src.faq_kb_structurer import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_faq_kb,
    build_faq_json_ld,
    handle_tool_call,
    main,
    parse_faq_markdown,
    render_faq_accordion_html,
)

SAMPLE_FAQ = """## Billing
### How do I download invoice receipts?
Open the billing portal and click Download PDF beside each paid cycle.

### How can I export invoice receipts?
Short.

## Security
### How do I rotate API tokens?
Revoke old tokens from settings and see [Billing](#billing).
Broken link [Nope](#does-not-exist).
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-faq-kb-structurer"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_faq_markdown",
        "audit_faq_kb",
        "build_faq_json_ld",
        "render_faq_accordion_html",
    }


def test_parse_faq_markdown_categories_and_entries() -> None:
    parsed = parse_faq_markdown(SAMPLE_FAQ)
    assert parsed["entry_count"] == 3
    assert parsed["categories"] == ["Billing", "Security"]
    assert parsed["entries"][0]["id"] == "FAQ-001"


def test_parse_faq_qa_prefix_style() -> None:
    md = "Q: What is SLA?\nA: 99.9 percent monthly uptime guarantee."
    parsed = parse_faq_markdown(md)
    assert parsed["entry_count"] == 1
    assert parsed["entries"][0]["question"] == "What is SLA?"


def test_audit_faq_kb_duplicates_thin_and_broken_refs() -> None:
    report = audit_faq_kb(SAMPLE_FAQ, similarity_threshold=0.45, min_answer_units=5)
    assert report["healthy"] is False
    assert report["duplicate_pair_count"] == 1
    assert report["thin_answer_count"] == 1
    assert report["broken_ref_count"] == 1


def test_build_faq_json_ld_structure() -> None:
    res = build_faq_json_ld(SAMPLE_FAQ)
    ld = res["json_ld"]
    assert ld["@type"] == "FAQPage"
    assert len(ld["mainEntity"]) == 3
    assert ld["mainEntity"][0]["acceptedAnswer"]["@type"] == "Answer"


def test_render_faq_accordion_html_zero_cdn_and_escaped() -> None:
    md = "## Help\n### Safe <script>?\nAnswer <tag> text."
    out = render_faq_accordion_html(md, title="Help <FAQ>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "<details" in doc
    assert "<script" not in doc
    assert "&lt;script&gt;" in doc
    assert "Help &lt;FAQ&gt;" in doc


def test_invalid_threshold_raises() -> None:
    with pytest.raises(ValueError, match="similarity_threshold"):
        audit_faq_kb(SAMPLE_FAQ, similarity_threshold=1.5)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("build_faq_json_ld", {"markdown": SAMPLE_FAQ})
    assert out["entry_count"] == 3
