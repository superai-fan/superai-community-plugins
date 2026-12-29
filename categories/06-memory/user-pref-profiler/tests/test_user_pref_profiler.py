"""Tests for user-pref-profiler plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import user_pref_profiler as mod  # noqa: E402


def test_manifest_valid() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-user-pref-profiler"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
    assert manifest["zero_trust_verified"] is True


def test_bilingual_extraction() -> None:
    res = mod.handle_tool(
        "pref_extract",
        {
            "messages": [
                {"text": "Please give concise answers in Chinese using bullet points.", "timestamp": "2026-12-20T00:00:00Z"},
                {"text": "不要使用表情符号，保持正式专业", "timestamp": "2026-12-21T00:00:00Z"},
            ]
        },
    )
    assert res["ok"] is True
    signals = res["result"]["signals"]
    pairs = {(s["key"], s["value"], s["polarity"]) for s in signals}
    assert ("response_language", "zh", "prefer") in pairs
    assert ("length", "concise", "prefer") in pairs
    assert ("structure", "bullets", "prefer") in pairs
    assert ("emojis", "emojis", "avoid") in pairs
    assert ("style", "formal", "prefer") in pairs


def test_recency_decay_and_conflict_resolution() -> None:
    signals = [
        {"category": "verbosity", "key": "length", "value": "detailed", "polarity": "prefer", "confidence": 0.9, "timestamp": "2026-09-01T00:00:00Z"},
        {"category": "verbosity", "key": "length", "value": "concise", "polarity": "prefer", "confidence": 0.85, "timestamp": "2026-12-24T00:00:00Z"},
    ]
    res = mod.handle_tool(
        "pref_resolve",
        {"signals": signals, "reference_time": "2026-12-25T00:00:00Z", "half_life_days": 30.0},
    )
    assert res["ok"] is True
    resolved = res["result"]["resolved"]
    assert len(resolved) == 1
    assert resolved[0]["value"] == "concise"
    assert len(res["result"]["conflicts"]) == 1
    assert res["result"]["conflicts"][0]["overridden"][0]["value"] == "detailed"


def test_synthesize_profile_end_to_end() -> None:
    res = mod.handle_tool(
        "pref_synthesize_profile",
        {
            "messages": [
                {"text": "I prefer English responses.", "timestamp": "2026-10-01T00:00:00Z"},
                {"text": "现在请改用中文回答，而且要简短。", "timestamp": "2026-12-24T00:00:00Z"},
                {"text": "Never use emojis.", "timestamp": "2026-12-24T00:00:00Z"},
            ],
            "reference_time": "2026-12-25T00:00:00Z",
        },
    )
    assert res["ok"] is True
    profile = res["result"]
    assert profile["preferences"]["language"]["response_language"]["value"] == "zh"
    assert profile["preferences"]["verbosity"]["length"]["value"] == "concise"
    assert any(a["value"] == "emojis" for a in profile["avoid"])
    assert "Respond in zh." in profile["prompt_instructions"]
    assert "Avoid emojis." in profile["prompt_instructions"]


def test_custom_preference_and_min_score_filter() -> None:
    extracted = mod.handle_tool("pref_extract", {"messages": [{"text": "I prefer dark theme mode", "timestamp": "2026-01-01T00:00:00Z"}]})
    assert extracted["result"]["signal_count"] == 1
    assert extracted["result"]["signals"][0]["category"] == "custom"

    pruned = mod.handle_tool(
        "pref_resolve",
        {"signals": extracted["result"]["signals"], "reference_time": "2026-12-25T00:00:00Z", "half_life_days": 15.0, "min_score": 0.1},
    )
    assert pruned["result"]["resolved"] == []


def test_errors_and_cli_main(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("pref_extract", {"messages": "bad"})["ok"] is False
    assert mod.handle_tool("pref_resolve", {"signals": [], "half_life_days": 0})["ok"] is False
    assert mod.handle_tool("pref_resolve", {"signals": [{"value": "x", "polarity": "maybe"}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3

    rc = mod.main(["--tool", "pref_extract", "--args", json.dumps({"messages": [{"text": "Always use JSON"}]})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["signal_count"] == 1
