"""Tests for onboarding-faq-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import onboarding_faq_sim as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _base_faqs() -> list[dict]:
    return [
        {"id": "F1", "question": "How do I reset my password?", "answer": "Open Security Settings and click Reset Password."},
        {"id": "F2", "question": "How to export invoices as CSV?", "answer": "Visit Billing > Invoices > Export CSV."},
        {"id": "F3", "question": "Where are audit retention logs?", "answer": "Under Compliance > Retention."},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-onboarding-faq-sim"
    assert manifest["slug"] == "onboarding-faq-sim"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_simulate_faq_coverage_hits_and_misses() -> None:
    queries = [
        "reset my password",
        "export invoices csv",
        "configure SSO SAML identity provider",
        "setup SAML SSO login",
    ]
    res = mod.simulate_faq_coverage(_base_faqs(), queries)
    assert res["hit_count"] >= 2
    assert res["miss_count"] >= 1
    assert any("SSO" in q for q in res["missed_queries"])


def test_cluster_blind_spots() -> None:
    missed = [
        "configure SSO SAML provider",
        "setup SSO SAML login",
        "delete workspace permanently",
    ]
    cl = mod.cluster_blind_spots(missed, similarity_threshold=0.25)
    assert cl["cluster_count"] == 2
    assert cl["clusters"][0]["query_count"] == 2
    assert "sso" in cl["clusters"][0]["topic_keywords"]


def test_compare_faq_revisions_shows_improvement() -> None:
    queries = ["reset password", "configure SSO SAML"]
    expanded = _base_faqs() + [{"id": "F4", "question": "How do I configure SSO SAML?", "answer": "Open Identity > SAML SSO."}]
    cmp_res = mod.compare_faq_revisions(_base_faqs(), expanded, queries)
    assert cmp_res["verdict"] == "improved"
    assert cmp_res["misses_resolved"] >= 1


def test_find_unused_faqs() -> None:
    unused = mod.find_unused_faqs(_base_faqs(), ["reset my password"])
    assert "F2" in unused["unused_faq_ids"]
    assert "F3" in unused["unused_faq_ids"]


def test_render_coverage_report_markdown_and_json() -> None:
    sim = mod.simulate_faq_coverage(_base_faqs(), ["reset password", "helicopter pricing"])
    md = mod.render_coverage_report(sim, fmt="markdown", title="Onboarding Gaps")
    assert "# Onboarding Gaps" in md["rendered"]
    assert "## Uncovered Queries" in md["rendered"]

    js = mod.render_coverage_report(sim, fmt="json")
    assert json.loads(js["rendered"])["query_count"] == 2


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("simulate_faq_coverage", {"faqs": [], "queries": ["a"]})["ok"] is False
    assert mod.handle_tool("simulate_faq_coverage", {"faqs": _base_faqs(), "queries": [], "hit_threshold": 0.2, "partial_threshold": 0.5})["ok"] is False
    assert mod.handle_tool("render_coverage_report", {"simulation": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "simulate_faq_coverage",
        "--args", json.dumps({"faqs": _base_faqs(), "queries": ["reset password"]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["hit_count"] == 1
