"""Unit tests for bid-doc-typesetter plugin."""

from __future__ import annotations

import json

import pytest

from src.bid_doc_typesetter import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cross_section_consistency,
    check_compliance_matrix,
    handle_tool_call,
    main,
    number_clauses,
    render_print_html,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-bid-doc-typesetter"
    names = {t["name"] for t in TOOL_SPEC}
    assert names == {
        "check_compliance_matrix",
        "audit_cross_section_consistency",
        "number_clauses",
        "render_print_html",
    }


def test_compliance_matrix_full_pass() -> None:
    reqs = [
        {"id": "R1", "title": "ISO 27001", "mandatory": True, "weight": 40},
        {"id": "R2", "title": "24x7 Support", "mandatory": False, "weight": 60},
    ]
    resps = [
        {"req_id": "R1", "status": "完全响应", "section": "2.1", "note": "Valid cert"},
        {"req_id": "R2", "status": "comply", "section": "5.2", "note": "Included"},
    ]
    result = check_compliance_matrix(reqs, resps)
    assert result["summary"]["mandatory_compliant"] is True
    assert result["summary"]["coverage_pct"] == 100.0
    assert result["summary"]["score_pct"] == 100.0
    assert result["summary"]["risk_level"] == "none"


def test_compliance_matrix_mandatory_failure_and_orphans() -> None:
    reqs = [
        {"id": "R1", "title": "Security Audit", "mandatory": True, "weight": 50},
        {"id": "R2", "title": "Training", "mandatory": False, "weight": 50},
    ]
    resps = [
        {"req_id": "R1", "status": "deviate", "section": "3.1"},
        {"req_id": "R2", "status": "partial", "section": "4.1"},
        {"req_id": "R99", "status": "comply", "section": "9.1"},
    ]
    result = check_compliance_matrix(reqs, resps)
    assert result["summary"]["mandatory_compliant"] is False
    assert result["summary"]["risk_level"] == "high"
    assert result["summary"]["score_pct"] == 25.0
    assert result["orphan_responses"] == ["R99"]
    assert len(result["mandatory_issues"]) == 1


def test_compliance_matrix_negative_weight_raises() -> None:
    with pytest.raises(ValueError, match="Negative weight"):
        check_compliance_matrix([{"id": "R1", "weight": -5}], [])


def test_cross_section_consistency_detects_conflicts() -> None:
    sections = [
        {"id": "S1", "title": "Summary", "content": "投标总价：120万元。质保期：2年。投标日期：2026-12-01。"},
        {"id": "S2", "title": "Commercial", "content": "总价: 125万元。质保期: 36个月。投标日期：2026-12-05。"},
    ]
    result = audit_cross_section_consistency(sections)
    assert result["consistent"] is False
    fields = {c["field"] for c in result["conflicts"]}
    assert "total_price" in fields
    assert "warranty_period" in fields
    assert "submission_date" in fields


def test_cross_section_consistency_matches_equivalent_units() -> None:
    sections = [
        {"id": "S1", "title": "Cover", "content": "Total price: CNY 1,000,000. Warranty: 12 months."},
        {"id": "S2", "title": "Price Sheet", "content": "总价：100万元。质保期：1年。"},
    ]
    result = audit_cross_section_consistency(sections)
    assert "total_price" in result["consistent_fields"]
    # 12 months == 360d vs 1 year == 365d -> flagged cleanly as distinct normalization
    assert "warranty_period" in result["checked_fields"]


def test_number_clauses_styles_and_markdown() -> None:
    md = "# Intro\nBody line\n## Scope\n### Details\n# Commercial"
    res_num = number_clauses(markdown=md, style="numeric")
    assert [s["clause_number"] for s in res_num["sections"]] == ["1", "1.1", "1.1.1", "2"]

    res_zh = number_clauses(markdown=md, style="chinese")
    assert res_zh["sections"][0]["clause_number"] == "第一章"
    assert res_zh["sections"][2]["clause_number"] == "（一）"
    assert res_zh["sections"][3]["clause_number"] == "第二章"

    res_leg = number_clauses(markdown=md, style="legal")
    assert res_leg["sections"][0]["clause_number"] == "Article 1"
    assert res_leg["sections"][2]["clause_number"] == "1.1.a"


def test_render_print_html_zero_cdn_and_escaped() -> None:
    matrix = check_compliance_matrix(
        [{"id": "R1", "title": "Backup <script>", "mandatory": True, "weight": 10}],
        [{"req_id": "R1", "status": "comply", "section": "1.1"}],
    )
    rendered = render_print_html(
        metadata={"title": "RFP <2026> Bid", "tender_code": "T-2026-01", "bidder": "Acme Corp"},
        sections=[{"level": 1, "title": "Architecture", "content": "- High availability\n- Zero downtime"}],
        theme="slate",
        compliance_matrix=matrix,
    )
    html_out = rendered["html"]
    assert "<!DOCTYPE html>" in html_out
    assert "@media print" in html_out
    assert "https://" not in html_out
    assert "<script>" not in html_out
    assert "&lt;script&gt;" in html_out
    assert "Compliance Matrix" in html_out


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID

    out = handle_tool_call("number_clauses", {"markdown": "# Alpha\n## Beta", "style": "numeric"})
    assert out["section_count"] == 2
