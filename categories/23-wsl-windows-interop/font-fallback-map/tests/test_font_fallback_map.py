"""Unit tests for font-fallback-map."""

from __future__ import annotations

import json
import pytest

from src.font_fallback_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_font_stack,
    build_fallback_stack,
    compare_os_coverage,
    export_editor_config,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-font-fallback-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_fallback_stack",
        "audit_font_stack",
        "export_editor_config",
        "compare_os_coverage",
    }


def test_build_fallback_stack_nerd_cjk() -> None:
    res = build_fallback_stack(os_name="windows", preset="nerd_cjk", primary_latin="JetBrains Mono")
    assert res["stack"][0] == "JetBrains Mono"
    assert res["stack"][-1] == "monospace"
    assert res["coverage"]["cjk"] is True
    assert res["coverage"]["symbols"] is True
    assert "'JetBrains Mono'" in res["css_font_family"]


def test_build_fallback_stack_minimal() -> None:
    res = build_fallback_stack(os_name="linux", preset="minimal")
    assert res["coverage"]["cjk"] is False
    assert res["coverage"]["symbols"] is False


def test_audit_font_stack_detects_issues() -> None:
    res = audit_font_stack(["Arial", "Consolas", "Consolas"], require_cjk=True, require_symbols=True)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "PROPORTIONAL_FONT_IN_STACK",
        "DUPLICATE_FONT",
        "MISSING_CJK_FALLBACK",
        "MISSING_SYMBOL_FALLBACK",
        "MISSING_GENERIC_MONOSPACE",
    } <= codes


def test_audit_font_stack_clean() -> None:
    built = build_fallback_stack(os_name="wsl", preset="nerd_cjk")
    res = audit_font_stack(built["stack"], require_cjk=True, require_symbols=True)
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_export_editor_config_all_formats() -> None:
    ed = json.loads(export_editor_config(os_name="wsl", target_format="editor_json")["rendered"])
    assert "editor.fontFamily" in ed

    term = json.loads(export_editor_config(os_name="windows", target_format="terminal_json")["rendered"])
    assert "face" in term["font"]

    css = export_editor_config(os_name="linux", target_format="css")["rendered"]
    assert "--font-mono-stack:" in css

    xml = export_editor_config(os_name="macos", target_format="fontconfig_xml")["rendered"]
    assert "<fontconfig>" in xml


def test_compare_os_coverage() -> None:
    res = compare_os_coverage(preset="cjk_clean")
    assert res["os_count"] == 4
    assert res["all_cover_cjk"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_fallback_stack", {"os_name": "wsl"})
    assert res["coverage"]["cjk"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        export_editor_config(target_format="ini")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
