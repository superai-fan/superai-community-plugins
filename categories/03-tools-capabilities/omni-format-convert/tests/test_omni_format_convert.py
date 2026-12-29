"""Tests for omni-format-convert plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import omni_format_convert as mod


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == mod.PLUGIN_ID == "superai-omni-format-convert"
    assert data["slug"] == "omni-format-convert"
    assert data["category"] == "工具与能力"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True


def test_csv_to_json_and_markdown() -> None:
    csv_text = "name,score\nAlice,95\nBob,88"
    res_json = mod.handle_tool(
        "convert_format",
        {"content": csv_text, "source_format": "csv", "target_format": "json"},
    )
    assert res_json["ok"] is True
    rows = json.loads(res_json["result"]["output"])
    assert rows == [{"name": "Alice", "score": "95"}, {"name": "Bob", "score": "88"}]

    res_md = mod.handle_tool(
        "convert_format",
        {"content": csv_text, "source_format": "csv", "target_format": "markdown"},
    )
    assert res_md["ok"] is True
    md_out = res_md["result"]["output"]
    assert "| name | score |" in md_out
    assert "| Alice | 95 |" in md_out


def test_markdown_to_tsv_roundtrip() -> None:
    md_text = "| city | pop |\n| --- | --- |\n| Tokyo | 14 |\n| Paris | 2 |"
    res = mod.handle_tool(
        "convert_format",
        {"content": md_text, "source_format": "markdown", "target_format": "tsv"},
    )
    assert res["ok"] is True
    lines = res["result"]["output"].splitlines()
    assert lines == ["city\tpop", "Tokyo\t14", "Paris\t2"]


def test_yaml_toml_ini_xml_conversions() -> None:
    yaml_text = "app:\n  name: demo\n  port: 8080\n  debug: true\n"
    res_toml = mod.handle_tool(
        "convert_format",
        {"content": yaml_text, "source_format": "yaml", "target_format": "toml"},
    )
    assert res_toml["ok"] is True
    assert "[app]" in res_toml["result"]["output"]
    assert "port = 8080" in res_toml["result"]["output"]

    res_ini = mod.handle_tool(
        "convert_format",
        {"content": res_toml["result"]["output"], "source_format": "toml", "target_format": "ini"},
    )
    assert res_ini["ok"] is True
    assert "name = demo" in res_ini["result"]["output"]

    res_xml = mod.handle_tool(
        "convert_format",
        {"content": '{"note":{"title":"hi","body":"ok"}}', "source_format": "json", "target_format": "xml"},
    )
    assert res_xml["ok"] is True
    assert "<title>hi</title>" in res_xml["result"]["output"]


def test_xml_blocks_dtd_entity() -> None:
    bad_xml = "<!DOCTYPE foo [<!ENTITY x 'bar'>]><foo>&x;</foo>"
    res = mod.handle_tool("validate_format", {"content": bad_xml, "format": "xml"})
    assert res["ok"] is False
    assert "DTD" in res["error"]


def test_detect_format_and_errors() -> None:
    assert mod.handle_tool("detect_format", {"content": '{"a": 1}'})["result"]["format"] == "json"
    assert mod.handle_tool("detect_format", {"content": "<root><a/></root>"})["result"]["format"] == "xml"
    assert mod.handle_tool("detect_format", {"content": "| a | b |\n| --- | --- |\n| 1 | 2 |"})["result"]["format"] == "markdown"
    assert mod.handle_tool("detect_format", {"content": "   "})["result"]["format"] == "unknown"

    bad_fmt = mod.handle_tool("convert_format", {"content": "{}", "source_format": "json", "target_format": "parquet"})
    assert bad_fmt["ok"] is False
    assert mod.handle_tool("missing_tool", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    code = mod.main([
        "--tool", "validate_format",
        "--args", json.dumps({"content": '{"ok": true}', "format": "json"}),
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["result"]["valid"] is True

    assert mod.main(["--tool", "validate_format", "--args", "{bad"]) == 1
