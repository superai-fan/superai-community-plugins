"""Tests for template-jinja-lite plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import template_jinja_lite as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-template-jinja-lite"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_render_variables_and_filters() -> None:
    tpl = "Hello {{ user.name | trim | upper }}! Tags: {{ tags | join(' / ') }} Fallback: {{ missing | default('N/A') }}"
    res = mod.render_template(tpl, {"user": {"name": "  ada  "}, "tags": ["a", "b"]})
    assert res["rendered"] == "Hello ADA! Tags: a / b Fallback: N/A"


def test_render_conditionals_and_autoescape() -> None:
    tpl = "{% if score >= 90 %}A{% elif score >= 80 %}B{% else %}C{% endif %} {{ note }}"
    out = mod.render_template(tpl, {"score": 85, "note": "<b>ok</b>"}, autoescape=True)
    assert out["rendered"] == "B &lt;b&gt;ok&lt;/b&gt;"


def test_render_for_loop_and_else() -> None:
    tpl = "{% for x in items %}{{ loop.index }}:{{ x }}{% if not loop.last %},{% endif %}{% else %}EMPTY{% endfor %}"
    assert mod.render_template(tpl, {"items": ["p", "q"]})["rendered"] == "1:p,2:q"
    assert mod.render_template(tpl, {"items": []})["rendered"] == "EMPTY"


def test_sandbox_blocks_dunder_access() -> None:
    out = mod.handle_tool("render_template", {"template": "{{ x.__class__ }}", "context": {"x": {}}})
    assert out["ok"] is False
    assert "Sandbox blocked" in out["error"]


def test_extract_variables_and_lint() -> None:
    tpl = "{% if active %}{{ user.name | upper }}{% for t in tags %}{{ t }}{% endfor %}{% endif %} {{ missing | bogus }}"
    info = mod.extract_variables(tpl)
    assert info["root_variables"] == ["active", "missing", "tags", "user"]
    assert info["unknown_filters"] == ["bogus"]

    lint = mod.lint_template(tpl, context={"active": True, "user": {"name": "a"}, "tags": []})
    assert lint["valid"] is False
    assert "missing" in lint["missing_variables"]


def test_batch_render_isolates_errors() -> None:
    tpl = "Hi {{ name }}"
    res = mod.batch_render(tpl, [{"name": "Ada"}, {}], strict_undefined=True)
    assert res["total"] == 2
    assert res["success_count"] == 1
    assert res["error_count"] == 1


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("render_template", {"template": "{% if a %}open"})["ok"] is False
    assert mod.handle_tool("render_template", {"template": "{{ missing }}", "strict_undefined": True})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("list_filters", {})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "list_filters"
    assert ok["result"]["count"] >= 15


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"template": "{{ msg | lower }}", "context": {"msg": "HI"}})
    assert mod.main(["--tool", "render_template", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["rendered"] == "hi"
