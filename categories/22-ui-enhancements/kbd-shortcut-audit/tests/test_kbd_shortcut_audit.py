"""Unit tests for superai-kbd-shortcut-audit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_shortcut_conflicts,
    export_cheatsheet,
    handle_tool_call,
    normalize_keybinding,
    translate_keybindings,
)
from src.kbd_shortcut_audit import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-kbd-shortcut-audit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "normalize_keybinding",
        "audit_shortcut_conflicts",
        "translate_keybindings",
        "export_cheatsheet",
    ]


def test_normalize_keybinding_cross_os_and_symbols() -> None:
    res = normalize_keybinding("shift+cmdorctrl+p", target_os="mac")
    assert res["portable"] == "Shift+Mod+P"
    assert res["mac"] == "Shift+Meta+P"
    assert res["mac_symbols"] == "⇧⌘P"
    assert res["win_linux"] == "Ctrl+Shift+P"

    sym = normalize_keybinding("⌘⌥i", target_os="mac")
    assert sym["mac"] == "Alt+Meta+I"
    assert sym["mac_symbols"] == "⌥⌘I"


def test_normalize_chord_and_literal_plus() -> None:
    chord = normalize_keybinding("ctrl+k ctrl+s", target_os="win")
    assert chord["is_chord"] is True
    assert chord["canonical"] == "Ctrl+K Ctrl+S"
    zoom = normalize_keybinding("Ctrl++", target_os="win")
    assert zoom["canonical"] == "Ctrl++"


def test_normalize_invalid_keybinding() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        normalize_keybinding("   ")
    with pytest.raises(ValueError, match="exactly one primary key"):
        normalize_keybinding("Ctrl+A+B")


def test_audit_detects_exact_prefix_os_and_browser_conflicts() -> None:
    bindings = [
        {"command": "save_a", "key": "Ctrl+S", "context": "global"},
        {"command": "save_b", "key": "ctrl+s", "context": "editor"},
        {"command": "prefix_cmd", "key": "Ctrl+K", "context": "editor"},
        {"command": "chord_cmd", "key": "Ctrl+K Ctrl+S", "context": "editor"},
        {"command": "close_win", "key": "Alt+F4", "context": "global"},
        {"command": "new_tab", "key": "Ctrl+T", "context": "global"},
    ]
    report = audit_shortcut_conflicts(bindings, target_os="win", check_browser=True)
    assert report["clean"] is False
    assert report["summary"]["exact"] == 1
    assert report["summary"]["prefix"] == 1
    assert report["summary"]["os_reserved"] == 1
    assert report["summary"]["browser_reserved"] == 1
    assert report["score"] < 50


def test_audit_clean_disjoint_contexts() -> None:
    bindings = [
        {"command": "editor_save", "key": "Ctrl+Shift+Y", "context": "editor"},
        {"command": "term_save", "key": "Ctrl+Shift+Y", "context": "terminal"},
    ]
    report = audit_shortcut_conflicts(bindings, target_os="win", check_browser=True)
    assert report["clean"] is True
    assert report["score"] == 100


def test_translate_keybindings_mac_to_win_and_back() -> None:
    mac_to_win = translate_keybindings(
        [{"command": "palette", "key": "Cmd+Shift+P"}],
        source_os="mac",
        target_os="win",
    )
    assert mac_to_win["bindings"][0]["translated_key"] == "Ctrl+Shift+P"

    win_to_mac = translate_keybindings(
        [{"command": "palette", "key": "Ctrl+Shift+P"}],
        source_os="win",
        target_os="mac",
    )
    assert win_to_mac["bindings"][0]["translated_key"] == "Shift+Meta+P"


def test_export_cheatsheet_markdown_and_html_zero_cdn() -> None:
    items = [
        {"command": "save", "key": "Mod+S", "category": "File", "description": "Save <file>"},
        {"command": "keys", "key": "Mod+K Mod+S", "category": "General", "description": "Open shortcuts"},
    ]
    md = export_cheatsheet(items, title="Demo Keys", fmt="markdown", target_os="win")
    assert "## File" in md["content"]
    assert "`Ctrl+S`" in md["content"]

    page = export_cheatsheet(items, title="Demo Keys", fmt="html", target_os="win")
    markup = page["content"]
    assert "<kbd>Ctrl</kbd>" in markup
    assert "Save &lt;file&gt;" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("normalize_keybinding", {"binding": "Mod+Enter", "target_os": "win"})
    assert res["canonical"] == "Ctrl+Enter"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
