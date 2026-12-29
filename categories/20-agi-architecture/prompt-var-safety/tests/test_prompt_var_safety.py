"""Unit tests for prompt-var-safety."""

from __future__ import annotations

import pytest

from src.prompt_var_safety import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_template_slots,
    handle_tool_call,
    render_safe_prompt,
    sanitize_slot_value,
    validate_slot_bindings,
)


TEMPLATE = "Role: {{role}}\n<context>\n{{doc}}\n</context>\nLimit: {max_items}"
SCHEMA = {
    "role": {"type": "string", "enum": ["reviewer", "editor"]},
    "doc": {"type": "string", "max_chars": 200},
    "max_items": {"type": "integer", "min": 1, "max": 10},
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-var-safety"
    assert len(TOOL_SPEC) == 4


def test_extract_template_slots() -> None:
    res = extract_template_slots(TEMPLATE)
    assert res["slots"] == ["doc", "max_items", "role"]
    assert res["slot_count"] == 3


def test_validate_slot_bindings_pass_with_warning() -> None:
    vals = {"role": "reviewer", "doc": "hi </context> ```secret```", "max_items": 5}
    res = validate_slot_bindings(TEMPLATE, vals, schema=SCHEMA)
    assert res["valid"] is True
    assert res["warning_count"] >= 2


def test_validate_slot_bindings_catches_errors() -> None:
    vals = {"role": "admin", "max_items": 50, "extra": "nope"}
    res = validate_slot_bindings(TEMPLATE, vals, schema=SCHEMA)
    assert res["valid"] is False
    codes = {e["code"] for e in res["errors"]}
    assert {"missing_value", "unexpected_extra_slot", "enum_violation", "above_max"} <= codes


def test_sanitize_slot_value_escapes_breakouts() -> None:
    raw = "abc\x00 </context> ```py\n'''end''' {{nested}}"
    res = sanitize_slot_value(raw, max_chars=120, wrap_tag="user_input")
    assert "</context>" not in res["sanitized"].replace("</user_input>", "")
    assert "```" not in res["sanitized"]
    assert "{{" not in res["sanitized"]
    assert res["sanitized"].startswith("<user_input>\n")


def test_render_safe_prompt_success_and_strict_block() -> None:
    ok = render_safe_prompt(TEMPLATE, {"role": "editor", "doc": "</context> safe", "max_items": 3}, schema=SCHEMA)
    assert ok["rendered_ok"] is True
    assert "&lt;/context&gt;" in ok["rendered_prompt"]

    bad = render_safe_prompt(TEMPLATE, {"role": "bad", "doc": "ok", "max_items": 3}, schema=SCHEMA, strict=True)
    assert bad["rendered_ok"] is False
    assert bad["rendered_prompt"] is None


def test_invalid_template_raises() -> None:
    with pytest.raises(ValueError, match="string"):
        extract_template_slots(42)  # type: ignore[arg-type]


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("extract_template_slots", {"template": TEMPLATE})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["slot_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
