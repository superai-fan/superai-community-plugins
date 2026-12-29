"""Unit tests for superai-terminal-theme-port."""

from __future__ import annotations

import json

import pytest

from src.terminal_theme_port import (
    DEFAULT_BASE16_THEME,
    PLUGIN_ID,
    SUPPORTED_FORMATS,
    audit_theme_contrast,
    convert_theme,
    export_bundle,
    handle_tool_call,
    list_formats,
    main,
    parse_theme,
)


def test_list_formats_metadata() -> None:
    info = list_formats()
    assert len(info["formats"]) == 7
    assert "ghostty" in info["formats"]
    assert info["ansi_to_base16"]["0_black"] == "base00"


def test_roundtrip_base16_to_all_formats_and_back() -> None:
    for fmt in SUPPORTED_FORMATS:
        converted = convert_theme("base16", fmt, DEFAULT_BASE16_THEME)
        assert converted["target_format"] == fmt
        reparsed = parse_theme(fmt, converted["output"])
        assert reparsed["background"] == "#1a1f29"
        assert reparsed["foreground"] == "#dce3ee"
        assert len(reparsed["ansi"]) == 16


def test_windows_terminal_json_format() -> None:
    res = convert_theme("base16", "windows_terminal", DEFAULT_BASE16_THEME, scheme="Harbor")
    data = json.loads(res["output"])
    assert data["name"] == "Harbor"
    assert data["background"] == "#1A1F29"
    assert data["brightPurple"] == "#C792EA"


def test_vscode_workbench_json_and_variant_detection() -> None:
    light_base16 = {
        "scheme": "Paper Day",
        "palette": dict(DEFAULT_BASE16_THEME["palette"], base00="#f8fafc", base05="#0f172a"),
    }
    res = convert_theme("base16", "vscode", light_base16)
    data = json.loads(res["output"])
    assert data["type"] == "light"
    assert data["colors"]["terminal.background"] == "#f8fafc"
    assert data["colors"]["terminal.ansiRed"] == "#f07178"


def test_parse_base16_yaml_text() -> None:
    yaml_text = '\n'.join([
        'scheme: "Night Owl"',
        'author: "Demo"',
        'base00: "011627"',
        'base05: "#d6deeb"',
        'base08: "ef5350"',
    ])
    parsed = parse_theme("base16", yaml_text)
    assert parsed["scheme"] == "Night Owl"
    assert parsed["background"] == "#011627"
    assert parsed["ansi"][1] == "#ef5350"


def test_export_bundle_multiple_targets() -> None:
    bundle = export_bundle("base16", DEFAULT_BASE16_THEME, targets=["alacritty", "ghostty", "kitty", "wezterm"])
    assert bundle["count"] == 4
    assert "[colors.primary]" in bundle["outputs"]["alacritty"]
    assert "palette = 1=#f07178" in bundle["outputs"]["ghostty"]
    assert "color1 #f07178" in bundle["outputs"]["kitty"]
    assert "ansi = [" in bundle["outputs"]["wezterm"]


def test_audit_theme_contrast_with_remediation() -> None:
    low_contrast = {
        "scheme": "Dim",
        "palette": dict(DEFAULT_BASE16_THEME["palette"], base00="#202020", base05="#333333", base03="#2e2e2e"),
    }
    report = audit_theme_contrast("base16", low_contrast, min_ratio=4.5, suggest_fixes=True)
    assert report["failed_count"] >= 2
    fg_fail = next(item for item in report["failures"] if item["slot"] == "foreground")
    assert fg_fail["suggested_foreground"].startswith("#")
    assert fg_fail["suggested_foreground"] != "#333333"


def test_invalid_format_and_hex_errors() -> None:
    with pytest.raises(ValueError):
        parse_theme("unknown_term", "{}")
    with pytest.raises(ValueError):
        convert_theme("base16", "kitty", {"scheme": "Bad", "palette": {"base00": "not-a-color"}})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("convert_theme", {
        "source_format": "base16",
        "target_format": "kitty",
        "content": DEFAULT_BASE16_THEME,
    })
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("missing_tool", {})
    assert err["ok"] is False

    code = main(["--list-tools"])
    assert code == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    assert len(spec["tools"]) == 4
