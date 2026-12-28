"""Tests for Message Template i18n plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import msg_template_i18n as mod


def test_render_safe_interpolation_and_defaults() -> None:
    catalog = {
        "en": {"greet": "Hello {name|friend}! Attack {obj.__class__} stays untouched."},
    }
    res = mod.render_template(catalog, "greet", "en", variables={"name": "Alice"})
    assert res["rendered"].startswith("Hello Alice!")
    assert "obj.__class__" in res["rejected_expressions"]

    defaulted = mod.render_template(catalog, "greet", "en", variables={})
    assert defaulted["rendered"].startswith("Hello friend!")


def test_pluralization_dict_and_inline() -> None:
    catalog = {
        "en": {
            "alerts_dict": {"zero": "No alerts", "one": "{count} alert", "other": "{count} alerts"},
            "alerts_inline": "Found {count, plural, =0 {no items} one {# item} other {# items}}.",
        }
    }
    assert mod.render_template(catalog, "alerts_dict", "en", variables={"count": 0})["rendered"] == "No alerts"
    assert mod.render_template(catalog, "alerts_dict", "en", variables={"count": 1})["rendered"] == "1 alert"
    assert mod.render_template(catalog, "alerts_dict", "en", variables={"count": 4})["rendered"] == "4 alerts"

    assert mod.render_template(catalog, "alerts_inline", "en", variables={"count": 0})["rendered"] == "Found no items."
    assert mod.render_template(catalog, "alerts_inline", "en", variables={"count": 1})["rendered"] == "Found 1 item."
    assert mod.render_template(catalog, "alerts_inline", "en", variables={"count": 3})["rendered"] == "Found 3 items."


def test_fallback_locale_resolution() -> None:
    res = mod.resolve_locale_chain("zh_CN", ["en", "zh"], fallback_locale="en")
    assert res["resolved"] == "zh"
    assert res["fallback_used"] is True
    assert res["chain"][:2] == ["zh-CN", "zh"]

    catalog = {
        "en": {"welcome": "Welcome {user}", "only_en": "Fallback text"},
        "zh": {"welcome": "欢迎 {user}"},
    }
    hit = mod.render_template(catalog, "only_en", "zh-CN")
    assert hit["locale_used"] == "en"
    assert hit["fallback_used"] is True
    assert hit["rendered"] == "Fallback text"


def test_lint_templates_detects_issues() -> None:
    catalog = {
        "en": {"greet": "Hello {name}", "bye": "Bye {name}"},
        "zh": {"greet": "你好 {user}", "extra": "多余"},
    }
    lint = mod.lint_templates(catalog, base_locale="en")
    assert lint["valid"] is False
    rules = {(f["locale"], f["key"], f["rule"]) for f in lint["findings"]}
    assert ("zh", "bye", "missing_key") in rules
    assert ("zh", "extra", "extra_key") in rules
    assert ("zh", "greet", "placeholder_mismatch") in rules


def test_handle_tool_strict_and_errors() -> None:
    catalog = {"en": {"msg": "Hi {name}"}}
    strict_fail = mod.handle_tool(
        "render_template",
        {"catalog": catalog, "key": "msg", "locale": "en", "variables": {}, "strict": True},
    )
    assert strict_fail["ok"] is False
    assert "missing" in strict_fail["error"]

    missing_key = mod.handle_tool("render_template", {"catalog": catalog, "key": "nope", "locale": "en"})
    assert missing_key["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-msg-template-i18n"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "render_template",
        "--args",
        json.dumps({"catalog": {"en": {"hi": "Hi {name}!"}}, "key": "hi", "locale": "en", "variables": {"name": "Kai"}}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["rendered"] == "Hi Kai!"


def test_manifest_fields() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID
    assert data["slug"] == "msg-template-i18n"
    assert data["category"] == "身份与通信"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
