"""Tests for desk-mascot-widget plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import desk_mascot_widget as mod  # noqa: E402


def test_pomodoro_cycle_and_long_break() -> None:
    state = None
    for idx in range(1, 5):
        r1 = mod.step_mascot("start_focus", state=state)
        assert r1["state"]["mood"] == "focus"
        r2 = mod.step_mascot("complete_pomodoro", state=r1["state"])
        assert r2["state"]["mood"] == "happy"
        assert r2["state"]["pomodoros_done"] == idx
        expected = "long_break" if idx == 4 else "short_break"
        assert r2["state"]["recommended_break"] == expected
        state = r2["state"]


def test_idle_ticks_transition_to_sleep() -> None:
    s = None
    for _ in range(3):
        res = mod.step_mascot("idle_tick", state=s)
        s = res["state"]
    assert s["mood"] == "sleep"
    assert s["idle_ticks"] == 3


def test_pet_and_reset_transitions() -> None:
    r = mod.step_mascot("pet", state={"mood": "idle", "happiness": 95, "energy": 50, "pomodoros_done": 2})
    assert r["state"]["mood"] == "happy"
    assert r["state"]["happiness"] == 100
    reset = mod.step_mascot("reset", state=r["state"])
    assert reset["state"]["mood"] == "idle"
    assert reset["state"]["pomodoros_done"] == 0


def test_bilingual_quips() -> None:
    both = mod.get_mascot_quip(mood="focus", lang="both", seed=1)
    assert "en" in both and "zh" in both
    zh = mod.get_mascot_quip(mood="stretch", lang="zh", seed=1)
    assert "text" in zh and "en" not in zh


def test_render_mascot_svg_escapes_caption() -> None:
    for mood in mod.MOODS:
        res = mod.render_mascot_svg(mood=mood, theme="sakura", size=160, caption="<Go & Focus!>")
        assert res["svg"].startswith("<svg ")
        assert res["svg"].endswith("</svg>")
        assert "&lt;Go &amp; Focus!&gt;" in res["svg"]
        assert "<Go" not in res["svg"]


def test_invalid_inputs() -> None:
    assert mod.handle_tool("step_mascot", {"event": "explode"})["ok"] is False
    assert mod.handle_tool("get_mascot_quip", {"mood": "angry"})["ok"] is False
    assert mod.handle_tool("render_mascot_svg", {"theme": "neon"})["ok"] is False
    assert mod.handle_tool("render_mascot_svg", {"size": 10})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["plugin_id"] == "superai-desk-mascot-widget"
    assert len(listing["tools"]) == 3

    assert mod.main(["--tool", "step_mascot", "--args", '{"event":"pet"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["state"]["mood"] == "happy"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-desk-mascot-widget"
    assert manifest["category"] == "娱乐"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
