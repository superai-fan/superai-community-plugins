"""Tests for faq-pair-extractor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import faq_pair_extractor as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-faq-pair-extractor"
    assert manifest["slug"] == "faq-pair-extractor"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_strip_conversational_filler_en_and_zh() -> None:
    en = mod.strip_conversational_filler("Hi there! Open Billing and click Export CSV. Hope this helps!")
    assert en["cleaned"] == "Open Billing and click Export CSV."
    assert en["chars_removed"] > 10

    zh = mod.strip_conversational_filler("您好，请在设置中重置密码。希望能帮到你！")
    assert zh["cleaned"] == "请在设置中重置密码。"


def test_score_faq_quality_ranks_complete_over_stub() -> None:
    good = mod.score_faq_quality(
        "How do I enable two-factor authentication?",
        "Open Security Settings, select Two-Factor Auth, and scan the setup code.",
    )
    bad = mod.score_faq_quality("Why is it?", "Not sure.")
    assert good["quality_score"] >= 85.0
    assert good["self_contained"] is True
    assert bad["quality_score"] < 40.0
    assert bad["self_contained"] is False


def test_extract_faq_pairs_from_messages_with_dedupe() -> None:
    msgs = [
        {"role": "user", "content": "Hi! How do I export invoices as CSV?"},
        {"role": "assistant", "content": "Great question! Open Billing, select Invoices, and click Export CSV. Hope that helps!"},
        {"role": "user", "content": "How do I export invoices as CSV please?"},
        {"role": "assistant", "content": "Sure! Open Billing and click Export CSV from the Invoices page."},
        {"role": "user", "content": "Can I configure webhook retries?"},
        {"role": "assistant", "content": "Yes, open Webhooks settings and set max_retries up to 5 with exponential backoff."},
    ]
    res = mod.extract_faq_pairs(messages=msgs)
    assert res["raw_pair_count"] == 3
    assert res["duplicates_removed"] == 1
    assert res["faq_count"] == 2
    assert all(f["id"].startswith("FAQ-") for f in res["faqs"])
    assert not res["faqs"][0]["answer"].startswith("Great question")


def test_extract_faq_pairs_from_transcript_bilingual() -> None:
    transcript = (
        "用户: 请问如何申请开具电子发票？\n"
        "客服: 您好，打开账单中心，点击发票管理并提交抬头信息即可开具。希望能帮到你。\n"
    )
    res = mod.extract_faq_pairs(transcript=transcript)
    assert res["faq_count"] == 1
    assert "账单中心" in res["faqs"][0]["answer"]
    assert "希望能帮到你" not in res["faqs"][0]["answer"]


def test_deduplicate_faqs_keeps_higher_quality() -> None:
    faqs = [
        {"question": "How do I reset password?", "answer": "Use settings.", "quality_score": 55.0},
        {"question": "How do I reset my password?", "answer": "Open Account Settings and click Reset Password.", "quality_score": 88.0},
    ]
    res = mod.deduplicate_faqs(faqs, similarity_threshold=0.65)
    assert res["duplicates_removed"] == 1
    assert res["faqs"][0]["quality_score"] == 88.0
    assert res["faqs"][0]["merged_count"] == 2


def test_export_faq_entries_markdown_and_json() -> None:
    faqs = [{"id": "FAQ-001", "question": "How to cancel?", "answer": "Open Billing > Cancel Plan.", "quality_score": 86.0}]
    md = mod.export_faq_entries(faqs, fmt="markdown", title="Support FAQ")
    assert "# Support FAQ" in md["rendered"]
    assert "### FAQ-001: How to cancel?" in md["rendered"]

    js = mod.export_faq_entries(faqs, fmt="json")
    assert json.loads(js["rendered"])["faq_count"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("extract_faq_pairs", {})["ok"] is False
    assert mod.handle_tool("deduplicate_faqs", {"faqs": [], "similarity_threshold": 2.0})["ok"] is False
    assert mod.handle_tool("export_faq_entries", {"faqs": [], "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "strip_conversational_filler",
        "--args", json.dumps({"text": "Hello! Open Settings to configure SSO. Hope this helps!"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["cleaned"] == "Open Settings to configure SSO."
