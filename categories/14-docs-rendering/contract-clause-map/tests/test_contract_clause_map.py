"""Unit tests for contract-clause-map plugin."""

from __future__ import annotations

import json

import pytest

from src.contract_clause_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_clause_checklist,
    extract_obligations_deadlines,
    handle_tool_call,
    main,
    parse_clause_tree,
    render_clause_diff_html,
)

SAMPLE_SAAS = """Article 1 Service Scope
The Provider shall deliver cloud analytics with 99.9% uptime SLA.
1.1 Security
Provider must notify Customer within 48 hours of any security breach.

Article 2 Fees and Payment
Customer shall pay all invoice fees within 30 days after receipt.

Article 3 Confidentiality
Both parties shall not disclose confidential information.

Article 4 Termination
Either party may terminate prior to 2027-06-30 with at least 30 days notice.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-contract-clause-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_clause_tree",
        "check_clause_checklist",
        "extract_obligations_deadlines",
        "render_clause_diff_html",
    }


def test_parse_clause_tree_nested_and_chinese() -> None:
    tree = parse_clause_tree(SAMPLE_SAAS)
    assert tree["clause_count"] == 5
    assert tree["top_level_count"] == 4
    assert len(tree["tree"][0]["children"]) == 1

    zh = parse_clause_tree("第一条 保密义务\n乙方应当在15个工作日内返还资料。\n第二条 违约责任\n甲方不得披露商业秘密。")
    assert zh["clause_count"] == 2
    assert zh["clauses"][0]["number"] == "第一条"


def test_check_clause_checklist_builtin_profile() -> None:
    report = check_clause_checklist(SAMPLE_SAAS, profile="saas")
    assert report["profile"] == "saas"
    assert report["present_count"] >= 5
    assert "Data Protection & Privacy" in report["missing_required"]
    assert report["risk_level"] in ("medium", "high")


def test_check_clause_checklist_custom_and_invalid_profile() -> None:
    custom = [{"key": "audit", "label": "Audit Rights", "required": True, "keywords": ["uptime"]}]
    res = check_clause_checklist(SAMPLE_SAAS, custom_checklist=custom)
    assert res["coverage_pct"] == 100.0
    assert res["risk_level"] == "none"

    with pytest.raises(ValueError, match="Unsupported profile"):
        check_clause_checklist("text", profile="unknown")


def test_extract_obligations_deadlines_and_dates() -> None:
    res = extract_obligations_deadlines(SAMPLE_SAAS)
    assert res["obligation_count"] >= 3
    assert any(o["polarity"] == "prohibition" for o in res["obligations"])
    assert res["deadline_count"] >= 2
    assert any(d["date"] == "2027-06-30" for d in res["explicit_dates"])


def test_render_clause_diff_html_changes_and_escaping() -> None:
    old_doc = "1. Fees\nPay within 30 days.\n2. Legacy\nOld clause."
    new_doc = "1. Fees\nPay within 15 days.\n3. Privacy <script>\nFollow privacy rules."
    diff = render_clause_diff_html(old_doc, new_doc, title="MSA <v2>")
    assert diff["summary"]["modified"] == 1
    assert diff["summary"]["removed"] == 1
    assert diff["summary"]["added"] == 1
    html_out = diff["html"]
    assert "<!DOCTYPE html>" in html_out
    assert "https://" not in html_out
    assert "<script>" not in html_out
    assert "&lt;script&gt;" in html_out
    assert "diff-del" in html_out and "diff-add" in html_out


def test_render_clause_diff_html_unchanged() -> None:
    doc = "1. Scope\nDeliver platform."
    diff = render_clause_diff_html(doc, doc)
    assert diff["change_count"] == 0
    assert diff["summary"]["unchanged"] == 1


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("parse_clause_tree", {"text": "1. Intro\nHello"})
    assert out["clause_count"] == 1
