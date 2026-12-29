"""Tests for reply-tone-rewriter plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import reply_tone_rewriter as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-reply-tone-rewriter"
    assert manifest["slug"] == "reply-tone-rewriter"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_analyze_message_tone_flags_jargon_and_passive() -> None:
    draft = "The report was reviewed by the team. In order to leverage synergy, we will circle back soon."
    res = mod.analyze_message_tone(draft)
    assert res["passive_voice_count"] >= 1
    assert "synergy" in res["jargon_hits"]
    assert "leverage" in res["jargon_hits"]
    assert "circle back" in res["jargon_hits"]
    assert res["scores"]["actionability"] >= 60.0


def test_analyze_message_tone_blunt_vs_diplomatic() -> None:
    blunt = mod.analyze_message_tone("You forgot the attachment. Obviously this is wrong, fix this ASAP!")
    polite = mod.analyze_message_tone("Thanks for the update! Please share the attachment by Friday so I can review it.")
    assert blunt["dominant_tone"] == "blunt"
    assert polite["scores"]["politeness"] > blunt["scores"]["politeness"]


def test_suggest_phrase_swaps_for_tones() -> None:
    draft = "In order to utilize synergy, please circle back as soon as possible."
    concise = mod.suggest_phrase_swaps(draft, target_tone="concise")
    assert concise["swap_count"] >= 3
    assert "synergy" not in concise["preview"].lower()

    dip = mod.suggest_phrase_swaps("You forgot to fix this ASAP.", target_tone="diplomatic")
    assert dip["swap_count"] >= 2
    assert "forgot" not in dip["preview"].lower()


def test_rewrite_message_draft_improves_score() -> None:
    draft = "In order to leverage synergy and utilize new tools, let's circle back as soon as possible."
    rw = mod.rewrite_message_draft(draft, target_tone="concise")
    assert rw["rewritten"] != draft
    assert len(rw["changes_applied"]) >= 3
    assert rw["overall_delta"] > 0


def test_compare_tone_variants_returns_all_four() -> None:
    draft = "Maybe we could circle back and leverage the new process ASAP."
    comp = mod.compare_tone_variants(draft)
    names = [v["target_tone"] for v in comp["variants"]]
    assert set(names) == set(mod.TONES)
    assert comp["recommended_tone"] in mod.TONES


def test_check_drafting_rubric_pass_and_fail() -> None:
    bad = "You forgot synergy and this is unacceptable."
    fail = mod.check_drafting_rubric(bad)
    assert fail["passed"] is False
    assert any(v.startswith("forbidden_jargon:") for v in fail["violations"])
    assert any(v.startswith("politeness_below_min:") for v in fail["violations"])

    good = "Thanks for sharing the draft. I will review it and send feedback by Friday."
    ok = mod.check_drafting_rubric(good)
    assert ok["passed"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("analyze_message_tone", {"text": "  "})["ok"] is False
    assert mod.handle_tool("suggest_phrase_swaps", {"text": "hi", "target_tone": "sarcastic"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "rewrite_message_draft",
        "--args", json.dumps({"text": "In order to leverage this, please send it.", "target_tone": "concise"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "use" in out["result"]["rewritten"].lower()
