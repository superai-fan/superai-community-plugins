"""Tests for citation-halluc-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import citation_halluc_qa as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-citation-halluc-qa"
    assert manifest["slug"] == "citation-halluc-qa"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/citation-halluc-qa"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_verify_grounding_clean_response() -> None:
    sources = [{"id": "1", "text": "Acme Corp reduced latency by 30% in 2026."}]
    res = mod.verify_grounding("Acme Corp reduced latency by 30% in 2026 [1].", sources, require_citations=True)
    assert res["verdict"] == "grounded"
    assert res["groundedness_score"] == 100.0
    assert res["findings"] == []


def test_verify_grounding_flags_fabricated_number_and_entity() -> None:
    sources = [{"id": "1", "text": "Alpha service reduced latency by 30% in 2025."}]
    res = mod.verify_grounding("Omega Corp reduced latency by 75% in 2026 [9].", sources)
    codes = {f["code"] for f in res["findings"]}
    assert "ungrounded_number" in codes
    assert "ungrounded_date" in codes
    assert "ungrounded_entity" in codes
    assert "invalid_citation" in codes
    assert res["verdict"] == "hallucination_risk"


def test_compare_claims_detects_negation_inversion() -> None:
    sources = [{"id": "1", "text": "The cluster does not allow public traffic."}]
    res = mod.compare_claims("The cluster allows public traffic.", sources)
    assert res["negation_inversion_count"] == 1
    assert res["claims"][0]["negation_inverted"] is True


def test_check_citations_uncited_claim() -> None:
    sources = [{"id": "S1", "text": "Budget is 500."}]
    res = mod.check_citations("Budget is 500. Everything works smoothly [S1].", sources)
    assert res["all_citations_valid"] is True
    assert len(res["uncited_factual_claims"]) == 1


def test_extract_facts() -> None:
    facts = mod.extract_facts("On 2026-12-26 Globex raised $12.5M and grew 40% [1].")
    assert "2026-12-26" in facts["dates"]
    assert "40%" in facts["numbers"]
    assert "Globex" in facts["entities"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("extract_facts", {"text": "Value is 42."})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("verify_grounding", {"response": " ", "sources": [{"id": "1", "text": "x"}]})["ok"] is False
    assert mod.handle_tool("verify_grounding", {"response": "ok", "sources": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"response": "Count is 10 [1].", "sources": [{"id": "1", "text": "Count is 10."}]})
    assert mod.main(["--tool", "verify_grounding", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "grounded"
