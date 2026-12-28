"""Tests for memory-persona-map plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import memory_persona_map as mod

TRAITS = [
    {"id": "t1", "key": "tone", "value": "concise", "origin": "explicit", "confidence": 0.9, "age_days": 5},
    {"id": "t2", "key": "tone", "value": "verbose", "origin": "inferred", "confidence": 0.85, "age_days": 1},
    {"id": "t3", "key": "lang", "value": "zh-CN", "origin": "pinned", "confidence": 0.8, "age_days": 200},
    {"id": "t4", "key": "lang", "value": "en-US", "origin": "explicit", "confidence": 1.0, "age_days": 1},
    {"id": "t5", "key": "old_guess", "value": "maybe", "origin": "inferred", "confidence": 0.2, "age_days": 200},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-memory-persona-map"
    assert manifest["slug"] == "memory-persona-map"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_reconcile_explicit_and_pinned_win() -> None:
    res = mod.reconcile_traits(TRAITS, half_life_days=60.0, min_score=0.15)
    assert res["profile"]["tone"]["value"] == "concise"
    assert res["profile"]["lang"]["value"] == "zh-CN"
    assert res["profile"]["lang"]["pinned"] is True
    assert res["dropped_count"] == 1
    assert res["conflicts_resolved"] == 2


def test_detect_contradictions_polarity() -> None:
    res = mod.detect_contradictions(TRAITS)
    assert res["contradiction_count"] == 2
    tone_c = next(c for c in res["contradictions"] if c["key"] == "tone")
    assert tone_c["polarity_clash"] is True
    assert tone_c["severity"] == "high"


def test_render_profile_formats_and_budget() -> None:
    md = mod.render_profile(TRAITS, max_tokens=60, fmt="markdown")
    assert "* lang: zh-CN (pinned)" in md["text"]
    assert md["estimated_tokens"] <= 60

    kv = mod.render_profile(TRAITS, max_tokens=60, fmt="kv")
    assert "lang=zh-CN" in kv["text"]


def test_diff_profiles() -> None:
    diff = mod.diff_profiles({"lang": {"value": "en"}, "old": "x"}, {"lang": {"value": "zh"}, "tone": "concise"})
    assert diff["added_count"] == 1
    assert diff["removed_count"] == 1
    assert diff["changed_count"] == 1


def test_explain_trait() -> None:
    exp = mod.explain_trait(TRAITS, "tone")
    assert exp["winner"]["value"] == "concise"
    assert len(exp["candidates"]) == 2


def test_validation_errors() -> None:
    assert mod.handle_tool("reconcile_traits", {"traits": [{"key": "k", "value": "v", "origin": "guess"}]})["ok"] is False
    assert mod.handle_tool("explain_trait", {"traits": TRAITS, "key": "missing"})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"traits": TRAITS}
    assert mod.main(["--tool", "reconcile_traits", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["profile"]["lang"]["value"] == "zh-CN"
