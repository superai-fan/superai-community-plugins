"""Tests for superai-py-regex-gen-safe."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-regex-gen-safe"
    assert data["slug"] == "py-regex-gen-safe"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_list_presets() -> None:
    res = handle_tool("list_presets", {})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    names = {p["name"] for p in res["result"]["presets"]}
    assert {"slug", "semver", "iso_date", "iso_datetime", "uuid", "email", "hex", "identifier"}.issubset(names)


def test_all_presets_are_safe_and_verified() -> None:
    for preset in ("slug", "semver", "iso_date", "iso_datetime", "uuid", "email", "hex", "identifier"):
        res = handle_tool("generate_preset_regex", {"preset": preset})
        assert res["ok"] is True
        assert res["result"]["safety"]["safe"] is True
        assert res["result"]["verification"]["all_passed"] is True


def test_build_custom_regex() -> None:
    res = handle_tool(
        "build_custom_regex",
        {"charset": "digits", "min_len": 4, "max_len": 6, "prefix": "ID-", "suffix": "X"},
    )
    assert res["ok"] is True
    assert res["result"]["safety"]["safe"] is True
    assert res["result"]["verification"]["all_passed"] is True
    assert res["result"]["pattern"] == r"^ID\-[0-9]{4,6}X$"


def test_check_regex_safety_flags_risks() -> None:
    r_nested = handle_tool("check_regex_safety", {"pattern": r"^(a+)+$"})
    assert r_nested["ok"] is True
    assert r_nested["result"]["safe"] is False
    assert "nested_quantifier_risk" in r_nested["result"]["warnings"]

    r_unanchored = handle_tool("check_regex_safety", {"pattern": r"[a-z]+"})
    assert "missing_anchors" in r_unanchored["result"]["warnings"]

    r_bad = handle_tool("check_regex_safety", {"pattern": r"[unclosed"})
    assert r_bad["result"]["valid"] is False


def test_verify_regex_suite_reports_failures() -> None:
    res = handle_tool(
        "verify_regex_suite",
        {"pattern": r"^[a-z]+$", "positive": ["ok", "BAD"], "negative": ["123", "stillok"]},
    )
    assert res["ok"] is True
    assert res["result"]["all_passed"] is False
    assert res["result"]["positive_failures"] == ["BAD"]
    assert res["result"]["negative_failures"] == ["stillok"]


def test_error_handling() -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("generate_preset_regex", {"preset": "nonexistent"})["ok"] is False
    assert handle_tool("build_custom_regex", {"charset": "unknown"})["ok"] is False
    assert handle_tool("build_custom_regex", {"min_len": 10, "max_len": 2})["ok"] is False
    assert handle_tool("check_regex_safety", {"pattern": ""})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"preset": "uuid"})
    assert main(["--tool", "generate_preset_regex", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["verification"]["all_passed"] is True
    assert main(["--tool", "generate_preset_regex", "--args", "{bad"]) == 1
