"""Tests for prompt-var-binder plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import prompt_var_binder as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-prompt-var-binder"
    assert manifest["slug"] == "prompt-var-binder"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-var-binder"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_bind_template_typed_and_escaped() -> None:
    tpl = "Mode={{mode}} Limit={limit} Tags={{tags}}\n<input>{{body}}</input>"
    slots = {
        "mode": {"type": "str", "enum": ["fast", "deep"]},
        "limit": {"type": "int", "default": 5},
        "tags": {"type": "list", "max_len": 3, "joiner": "|"},
        "body": {"type": "str", "escape": "xml", "max_len": 100},
    }
    res = mod.bind_template(tpl, slots, {"mode": "fast", "tags": ["a", "b"], "body": "x < y & z"})
    assert res["valid"] is True
    assert res["defaults_applied"] == ["limit"]
    assert "Mode=fast Limit=5 Tags=a|b" in res["rendered"]
    assert "<input>x &lt; y &amp; z</input>" in res["rendered"]


def test_bind_template_rejects_type_enum_and_len_errors() -> None:
    slots = {
        "n": {"type": "int"},
        "k": {"type": "str", "enum": ["a", "b"]},
        "s": {"type": "str", "max_len": 3},
    }
    res = mod.bind_template("{{n}} {{k}} {{s}}", slots, {"n": "not-int", "k": "c", "s": "toolong"})
    assert res["valid"] is False
    assert len(res["errors"]) == 3


def test_bind_template_strict_unused() -> None:
    res = mod.bind_template("Hi {u}", {"u": {"type": "str"}}, {"u": "Ada", "extra": 1}, strict_unused=True)
    assert res["valid"] is False
    assert any("unexpected binding 'extra'" in e for e in res["errors"])


def test_inspect_slots_detects_drift() -> None:
    rep = mod.inspect_slots("Hi {{a}} and {b}", {"a": {"type": "str"}, "c": {"type": "int"}})
    assert rep["aligned"] is False
    assert rep["undeclared_placeholders"] == ["b"]
    assert rep["unused_declared_slots"] == ["c"]


def test_validate_registry() -> None:
    reg = {
        "good": {"template": "Hi {{name}}", "slots": {"name": {"type": "str"}}},
        "bad": {"template": "Hi {{name}}", "slots": {"other": {"type": "str"}}},
    }
    out = mod.validate_registry(reg)
    assert out["all_valid"] is False
    assert out["invalid_templates"] == ["bad"]


def test_escape_value_modes() -> None:
    assert mod.escape_value("a<b>", "xml")["escaped"] == "a&lt;b&gt;"
    assert "```" in mod.escape_value("code", "markdown_fence")["escaped"]
    assert mod.escape_value('say "hi"', "json_string")["escaped"] == '"say \\"hi\\""'


def test_handle_tool_and_cli(capsys) -> None:
    assert mod.handle_tool("escape_value", {"value": "x", "mode": "bogus"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"template": "Hello {{who}}", "slots": {"who": {"type": "str"}}, "values": {"who": "World"}})
    assert mod.main(["--tool", "bind_template", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["rendered"] == "Hello World"
