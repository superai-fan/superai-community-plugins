"""Tests for cmd-palette-engine."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR / "src"))

import cmd_palette_engine as mod  # noqa: E402

SAMPLE_COMMANDS = [
    {"id": "file.open", "label": "Open File", "category": "File", "keybinding": "ctrl+o", "keywords": ["load"]},
    {"id": "file.save", "label": "Save File", "category": "File", "keybinding": "Ctrl+S"},
    {"id": "edit.find", "label": "Find In Workspace", "category": "Edit", "keybinding": "shift+control+f"},
    {"id": "view.palette", "label": "Toggle Command Palette", "category": "View", "keybinding": "Control+Shift+P"},
    {"id": "nav.quick", "label": "Quick Open", "category": "File", "keybinding": "control+o"},
    {"id": "term.clear", "label": "Clear Terminal", "category": "Terminal", "keybinding": "ctrl+s", "when": "terminal"},
]


def test_normalize_keybinding_variants() -> None:
    assert mod.normalize_keybinding("shift+control+k") == "Ctrl+Shift+K"
    assert mod.normalize_keybinding("option+meta+enter") == "Cmd+Alt+Enter"
    assert mod.normalize_keybinding("ctrl+k ctrl+s") == "Ctrl+K Ctrl+S"
    assert mod.normalize_keybinding("   ") == ""


def test_fuzzy_rank_and_mru_boost() -> None:
    res = mod.handle_tool("rank_commands", {
        "query": "op",
        "commands": SAMPLE_COMMANDS,
        "mru_ids": ["nav.quick"],
    })
    assert res["ok"] is True
    items = res["result"]["items"]
    assert items[0]["id"] in {"file.open", "nav.quick"}
    nav = next(i for i in items if i["id"] == "nav.quick")
    assert nav["mru_boost"] == 20.0
    assert mod.fuzzy_score("zzz", "Open File")[0] < 0


def test_rank_commands_category_filter_and_limit() -> None:
    res = mod.handle_tool("rank_commands", {
        "query": "",
        "commands": SAMPLE_COMMANDS,
        "category": "File",
        "limit": 2,
    })
    assert res["ok"] is True
    assert res["result"]["total_matched"] == 3
    assert len(res["result"]["items"]) == 2
    assert all(i["category"] == "File" for i in res["result"]["items"])


def test_detect_conflicts_hard_and_contextual() -> None:
    res = mod.handle_tool("detect_conflicts", {"commands": SAMPLE_COMMANDS})
    assert res["ok"] is True
    out = res["result"]
    assert out["conflict_count"] == 2
    assert out["hard_conflicts"] == 1
    assert out["contextual_conflicts"] == 1
    by_key = {c["keybinding"]: c for c in out["conflicts"]}
    assert by_key["Ctrl+O"]["severity"] == "hard"
    assert by_key["Ctrl+S"]["severity"] == "contextual"


def test_export_palette_html_escaped_and_self_contained() -> None:
    cmds = [{"id": "x.1", "label": "Run <b>Test</b>", "category": "Tools", "keybinding": "ctrl+o"}]
    res = mod.handle_tool("export_palette", {
        "commands": cmds,
        "title": "My & Palette",
        "theme": "light",
        "format": "both",
    })
    assert res["ok"] is True
    html_out = res["result"]["html"]
    assert "Run &lt;b&gt;Test&lt;/b&gt;" in html_out
    assert "My &amp; Palette" in html_out
    assert "https://" not in html_out
    assert "http://" not in html_out
    assert res["result"]["spec"]["groups"][0]["category"] == "Tools"


def test_error_handling() -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("rank_commands", {"commands": "bad"})["ok"] is False
    assert mod.handle_tool("rank_commands", {"commands": [{"id": "a"}]})["ok"] is False
    assert mod.handle_tool("export_palette", {"commands": SAMPLE_COMMANDS, "theme": "neon"})["ok"] is False
    assert mod.handle_tool("rank_commands", {"commands": SAMPLE_COMMANDS, "limit": 0})["ok"] is False


def test_cli_main_and_manifest(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-cmd-palette-engine"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool", "detect_conflicts",
        "--args", json.dumps({"commands": SAMPLE_COMMANDS}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["hard_conflicts"] == 1

    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "cmd-palette-engine"
    assert manifest["category"] == "UI 增强"
    assert manifest["zero_trust_verified"] is True
