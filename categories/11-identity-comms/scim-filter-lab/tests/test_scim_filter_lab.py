"""Tests for scim-filter-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import scim_filter_lab as mod


def _users() -> list[dict]:
    return [
        {
            "userName": "alice@example.com",
            "active": True,
            "score": 90,
            "name": {"familyName": "Smith"},
            "emails": [{"value": "alice@example.com", "type": "work", "primary": True}],
        },
        {
            "userName": "bob@example.test",
            "active": False,
            "score": 40,
            "name": {"familyName": "Jones"},
            "emails": [{"value": "bob@example.test", "type": "home", "primary": True}],
        },
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-scim-filter-lab"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_and_validate_filter() -> None:
    expr = 'userName sw "alice" and (active eq true or not (score lt 50))'
    assert mod.parse_scim_filter(expr)["valid"] is True
    val = mod.validate_scim_filter(expr, allowed_attributes=["userName", "active"])
    assert val["valid"] is False
    assert val["disallowed_attributes"] == ["score"]


def test_evaluate_operators_and_dotted_paths() -> None:
    alice = _users()[0]
    assert mod.evaluate_scim_filter('userName ew "example.com"', alice)["matched"] is True
    assert mod.evaluate_scim_filter('name.familyName eq "smith"', alice)["matched"] is True
    assert mod.evaluate_scim_filter('score ge 90 and userName co "alice"', alice)["matched"] is True
    assert mod.evaluate_scim_filter("active pr and score ne 10", alice)["matched"] is True


def test_value_path_filtering() -> None:
    expr = 'emails[type eq "work" and primary eq true]'
    res = mod.filter_scim_resources(expr, _users())
    assert res["totalResults"] == 1
    assert res["Resources"][0]["userName"] == "alice@example.com"


def test_explain_scim_filter() -> None:
    expr = 'emails[type eq "work"] and active eq true'
    info = mod.explain_scim_filter(expr)
    assert info["uses_value_path"] is True
    assert "emails" in info["attributes"]
    assert info["max_depth"] >= 3


def test_boolean_not_and_or() -> None:
    res = mod.filter_scim_resources('not (active eq true)', _users())
    assert res["totalResults"] == 1
    assert res["Resources"][0]["userName"] == "bob@example.test"


def test_syntax_errors_rejected() -> None:
    assert mod.parse_scim_filter('userName foo "x"')["valid"] is False
    assert mod.parse_scim_filter('userName eq unquoted')["valid"] is False
    assert mod.handle_tool("evaluate_scim_filter", {"filter_str": "(active eq true", "resource": {}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"filter_str": "active eq true", "resources": _users()})
    assert mod.main(["--tool", "filter_scim_resources", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["totalResults"] == 1
