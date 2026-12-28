"""Tests for speech-script-pace plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import speech_script_pace as mod


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == "superai-speech-script-pace"
    assert data["category"] == "语音与音频"
    assert data["execution_mode"] == "cloud_mcp"


def test_estimate_pacing_bilingual_and_target() -> None:
    script = "Welcome back, friends! [pause:1.5s] 今天我们分享三个提升录音质量的实用技巧。"
    res = mod.handle_tool("estimate_pacing", {"script": script, "target_seconds": 12})
    assert res["ok"] is True
    out = res["result"]
    assert out["en_words"] == 3
    assert out["cjk_chars"] > 10
    assert out["explicit_pause_s"] == 1.5
    assert out["estimated_seconds"] > out["speech_seconds"]
    assert out["fit_status"] in ("on_target", "too_long", "too_short")


def test_inject_breath_markers() -> None:
    long_en = "In this episode we cover microphones and room treatment and gain staging and noise reduction and vocal EQ and compression settings, before wrapping up with a short summary."
    res = mod.handle_tool("inject_breath_markers", {"script": long_en, "max_words_per_breath": 12})
    assert res["ok"] is True
    out = res["result"]
    assert out["breath_markers"] >= 1
    assert out["pause_markers"] >= 1
    assert "[breath]" in out["annotated_script"]


def test_lint_script_numbers_and_twisters() -> None:
    script = (
        "On 2026-05-01 revenue grew 25% to $1,250 thanks to Dr. Lee. "
        "Six slippery snails slid slowly southward. "
        "十四是十四，四十是四十，不要把十四念成四十。"
    )
    res = mod.handle_tool("lint_script", {"script": script})
    assert res["ok"] is True
    rules = {f["rule"] for f in res["result"]["findings"]}
    assert "expand_currency" in rules
    assert "expand_percent" in rules
    assert "expand_date" in rules
    assert "tongue_twister_alliteration" in rules
    assert "zh_tongue_twister" in rules
    assert res["result"]["readiness_score"] < 100


def test_chunk_teleprompter_cards() -> None:
    script = " ".join(["audio"] * 40)
    res = mod.handle_tool("chunk_teleprompter", {"script": script, "max_chars_per_line": 24, "max_lines_per_card": 2})
    assert res["ok"] is True
    cards = res["result"]["cards"]
    assert len(cards) >= 3
    assert cards[0]["start_s"] == 0.0
    assert cards[-1]["end_s"] == res["result"]["total_seconds"]


def test_errors_and_empty_inputs() -> None:
    assert mod.chunk_teleprompter("")["card_count"] == 0
    assert mod.handle_tool("estimate_pacing", {"script": "hi", "en_wpm": 0})["ok"] is False
    assert mod.handle_tool("chunk_teleprompter", {"script": "hi", "max_chars_per_line": 4})["ok"] is False
    assert mod.handle_tool("bogus", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 4

    rc = mod.main(["--tool", "estimate_pacing", "--args", json.dumps({"script": "Testing one two three."})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
