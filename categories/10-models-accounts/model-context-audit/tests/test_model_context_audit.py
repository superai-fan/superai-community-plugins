"""Tests for model-context-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import model_context_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-model-context-audit"
    assert manifest["slug"] == "model-context-audit"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/model-context-audit"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_locate_needles_zones_and_weights() -> None:
    text = ("A " * 50) + "NEEDLE_MID " + ("B " * 50)
    res = mod.locate_needles(text, ["NEEDLE_MID", "MISSING"])
    assert res["found_count"] == 1
    assert res["missing"] == ["MISSING"]
    assert res["middle_zone_count"] == 1
    loc = res["locations"][0]
    assert loc["zone"] == "middle"
    assert loc["attention_weight"] < 0.6


def test_detect_duplicates_exact_and_near() -> None:
    p1 = "The server must retry transient upstream failures with exponential backoff."
    p2 = "The server must retry transient upstream failures with exponential backoff."
    p3 = "The server must retry transient upstream failures using exponential backoff."
    doc = f"{p1}\n\n{p2}\n\n{p3}\n\nCompletely unrelated footer paragraph."
    res = mod.detect_duplicates(doc, threshold=0.8)
    assert res["exact_duplicate_count"] == 1
    assert res["near_duplicate_count"] == 1
    assert res["wasted_tokens"] > 0


def test_audit_context_scores_high_rot() -> None:
    filler = "Background filler sentence with neutral context words. " * 20
    dup = "Repeated noise block about legacy systems and archived logs."
    doc = f"{filler}\n\n{dup}\n\n{dup}\n\nYou must never ignore SECRET_RULE.\n\n{filler}"
    res = mod.audit_context(doc, needles=["SECRET_RULE"])
    assert res["context_rot_score"] >= 25.0
    assert res["buried_directive_ratio"] == 1.0
    assert res["recommendations"]


def test_suggest_reorder_bookends_rules_and_query() -> None:
    segs = [
        {"id": "q", "role": "query", "text": "Answer the question", "priority": 10},
        {"id": "r_low", "role": "reference", "text": "Minor note", "priority": 1},
        {"id": "r_hi", "role": "reference", "text": "Key doc", "priority": 9},
        {"id": "sys", "role": "system", "text": "Core rules", "priority": 10},
    ]
    out = mod.suggest_reorder(segs)
    assert out["ordered_ids"][0] == "sys"
    assert out["ordered_ids"][-1] == "q"
    assert out["reordered_count"] > 0


def test_audit_context_clean_low_risk() -> None:
    doc = "# Rules\nAlways cite sources.\n\n## Data\nUnique fact one.\n\n## Task\nSummarize briefly."
    res = mod.audit_context(doc)
    assert res["risk_level"] == "low"
    assert res["anchor_count"] >= 3


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("detect_duplicates", {"text": "One.\n\nTwo."})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("detect_duplicates", {"text": "x", "threshold": 0.1})["ok"] is False
    assert mod.handle_tool("suggest_reorder", {"segments": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"text": "Header.\n\n# Section\nBody."})
    assert mod.main(["--tool", "audit_context", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["anchor_count"] == 1
