"""Unit tests for prompt-var-linter plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_template_inventory,
    handle_tool_call,
    infer_input_schema,
    lint_template,
    render_safe,
)
from src.prompt_var_linter import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-prompt-var-linter"
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_template",
        "infer_input_schema",
        "render_safe",
        "extract_template_inventory",
    }


def test_lint_template_clean_and_defects():
    clean = lint_template("Hello {{user}}, summarize {{doc}}.", declared_vars=["user", "doc"], defaults={"user": "team"})
    assert clean["valid"] is True
    assert clean["style"] == "double"
    assert clean["required_without_default"] == ["doc"]

    bad = lint_template("Hi {user} and {{extra}} and {} and {{bad", declared_vars=["user", "unused"])
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "UNBALANCED_BRACES" in codes
    assert "MIXED_BRACE_STYLES" in codes
    assert "EMPTY_PLACEHOLDER" in codes
    assert "UNDECLARED_VARIABLE" in codes
    assert "UNUSED_VARIABLE" in codes


def test_infer_input_schema():
    res = infer_input_schema(
        "Translate {{text}} to {{lang}} with max {{limit}} words.",
        defaults={"lang": "zh", "limit": 100},
        descriptions={"text": "Source paragraph."},
    )
    schema = res["schema"]
    assert schema["required"] == ["text"]
    assert schema["properties"]["limit"]["type"] == "integer"
    assert schema["properties"]["lang"]["default"] == "zh"
    assert schema["properties"]["text"]["description"] == "Source paragraph."


def test_render_safe_strict_and_lenient():
    rendered = render_safe("Hi {{name}}, topic={{topic}}", values={"name": "Ada"}, defaults={"topic": "AI"})
    assert rendered["success"] is True
    assert rendered["rendered"] == "Hi Ada, topic=AI"
    assert rendered["defaults_used"] == ["topic"]

    with pytest.raises(ValueError, match="missing template variable"):
        render_safe("Hi {{name}}, {{missing}}", values={"name": "Ada"}, strict=True)

    lenient = render_safe("Hi {{name}}, {{missing}}", values={"name": "Ada"}, strict=False)
    assert lenient["success"] is False
    assert lenient["missing_vars"] == ["missing"]


def test_render_safe_serializes_dict_and_list():
    res = render_safe("Data: {{payload}}", values={"payload": {"a": 1}})
    assert '{"a": 1}' in res["rendered"]


def test_extract_template_inventory():
    inv = extract_template_inventory({"t1": "Hi {{user}} on {{topic}}", "t2": "Bye {user}"})
    assert inv["template_count"] == 2
    assert inv["style_consistent"] is False
    assert inv["shared_variables"] == ["user"]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        lint_template("   ")
    res = handle_tool_call("infer_input_schema", {"template": "Goal: {{g}}"})
    assert res["schema"]["required"] == ["g"]


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"template": "Run {{task}}", "values": {"task": "check"}})
    assert main(["--tool", "render_safe", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["rendered"] == "Run check"
