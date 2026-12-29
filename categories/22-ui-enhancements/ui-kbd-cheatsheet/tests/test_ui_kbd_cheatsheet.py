import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_shortcut_duplicates,
    export_cheatsheet_markdown,
    format_keycap_combo,
    handle_tool_call,
    render_cheatsheet_html,
)
from src.ui_kbd_cheatsheet import main

SAMPLE_GROUPS = [
    {
        "category": "Navigation",
        "items": [
            {"keys": "Mod+P", "action": "Quick Open"},
            {"keys": "Mod+Shift+P", "action": "Command Palette"},
        ],
    },
    {
        "category": "Editing",
        "items": [
            {"keys": "Mod+S", "action": "Save File"},
            {"keys": "Mod+Z", "action": "Undo"},
        ],
    },
]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ui-kbd-cheatsheet"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "format_keycap_combo",
        "detect_shortcut_duplicates",
        "render_cheatsheet_html",
        "export_cheatsheet_markdown",
    }


def test_format_keycap_combo_cross_os():
    mac = format_keycap_combo("Shift+Mod+P", "mac")
    assert mac["display"] == "⌘⇧P"
    assert "<kbd" in mac["html"]

    win = format_keycap_combo("Mod+Alt+Del", "win")
    assert win["display"] == "Ctrl+Alt+Del"

    linux = format_keycap_combo("Command+Enter", "linux")
    assert linux["display"] == "Super+Enter"


def test_detect_shortcut_duplicates():
    clean = detect_shortcut_duplicates(SAMPLE_GROUPS)
    assert clean["clean"] is True
    assert clean["total_shortcuts"] == 4

    dups = detect_shortcut_duplicates([
        {"category": "A", "items": [{"keys": "Shift+Mod+S", "action": "Save As"}]},
        {"category": "B", "items": [{"keys": "mod+shift+s", "action": "Snapshot"}]},
    ])
    assert dups["clean"] is False
    assert dups["duplicate_count"] == 1


def test_render_cheatsheet_html_zero_cdn_and_print():
    res = render_cheatsheet_html(SAMPLE_GROUPS, title="Editor Guide", os_mode="both", theme="dark", include_document=True)
    out = res["html"]
    assert "<!DOCTYPE html>" in out
    assert "@media print" in out
    assert "⌘⇧P" in out or ("⌘" in out and "⇧" in out)
    assert "Ctrl" in out
    assert "https://" not in out
    assert "<script" not in out.lower()
    assert res["shortcut_count"] == 4


def test_render_cheatsheet_escapes_html():
    res = render_cheatsheet_html([{"category": "<Cat>", "items": [{"keys": "Mod+K", "action": "<b>Kill</b>"}]}])
    assert "<Cat>" not in res["html"]
    assert "&lt;Cat&gt;" in res["html"]
    assert "&lt;b&gt;Kill&lt;/b&gt;" in res["html"]


def test_export_cheatsheet_markdown():
    md = export_cheatsheet_markdown(SAMPLE_GROUPS, title="App Keys")
    assert "# App Keys" in md["markdown"]
    assert "| Quick Open | `⌘P` | `Ctrl+P` |" in md["markdown"]
    assert md["shortcut_count"] == 4


def test_handle_tool_call_and_errors():
    out = handle_tool_call("format_keycap_combo", {"combo": "Mod+S", "os": "win"})
    assert out["display"] == "Ctrl+S"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    with pytest.raises(ValueError, match="non-empty"):
        format_keycap_combo("")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "export_cheatsheet_markdown",
        "--args",
        json.dumps({"groups": SAMPLE_GROUPS}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["shortcut_count"] == 4
