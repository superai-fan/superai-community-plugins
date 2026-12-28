"""Unit tests for prompt-lang-check."""

from __future__ import annotations

import pytest

from src.prompt_lang_check import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_multilingual_bundle,
    check_constraint_parity,
    compare_prompt_pair,
    extract_prompt_signature,
    handle_tool_call,
)


EN_PROMPT = (
    "You must answer concisely for {user_name} in strict JSON format.\n"
    "- Never expose private fields.\n"
    "- Cite up to 3 sources.\n"
    'Output: {"status": "ok", "score": 0}'
)

ZH_ALIGNED = (
    "你必须为 {user_name} 简洁回答，并严格使用 JSON 格式。\n"
    "- 禁止暴露隐私字段。\n"
    "- 最多引用 3 个来源。\n"
    '输出：{"status": "ok", "score": 0}'
)

ZH_DRIFT = (
    "请为 {username} 回答。\n"
    "- 尽量保持礼貌。\n"
    '输出：{"state": "ok"}'
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-lang-check"
    assert len(TOOL_SPEC) == 4


def test_extract_prompt_signature_features() -> None:
    sig = extract_prompt_signature(EN_PROMPT, locale="en")
    assert sig["placeholders"] == ["user_name"]
    assert sig["json_keys"] == ["score", "status"]
    assert "3" in sig["numbers"]
    assert sig["bullet_count"] == 2
    assert sig["constraints"]["must"] >= 1
    assert sig["constraints"]["forbid"] >= 1


def test_compare_prompt_pair_aligned() -> None:
    res = compare_prompt_pair(EN_PROMPT, ZH_ALIGNED, "en", "zh")
    assert res["verdict"] == "aligned"
    assert res["parity_score"] >= 90.0
    assert res["placeholder_diff"]["missing_in_target"] == []
    assert res["json_key_diff"]["missing_in_target"] == []
    assert res["bullet_delta"] == 0


def test_compare_prompt_pair_detects_drift() -> None:
    res = compare_prompt_pair(EN_PROMPT, ZH_DRIFT, "en", "zh")
    assert res["verdict"] == "drift_detected"
    codes = {i["code"] for i in res["issues"]}
    assert "placeholder_mismatch" in codes
    assert "json_key_mismatch" in codes
    assert "constraint_cue_missing" in codes


def test_audit_multilingual_bundle() -> None:
    res = audit_multilingual_bundle({"en": EN_PROMPT, "zh": ZH_ALIGNED, "ja": ZH_DRIFT}, reference_locale="en")
    assert res["target_count"] == 2
    assert res["all_aligned"] is False
    assert res["worst_locale"] == "ja"


def test_check_constraint_parity() -> None:
    res = check_constraint_parity({"en": EN_PROMPT, "zh": ZH_ALIGNED, "ja": "Hello world"}, reference_locale="en")
    assert res["parity_ok"] is False
    assert "zh" not in res["locale_gaps"]
    assert "ja" in res["locale_gaps"]
    assert "forbid" in res["locale_gaps"]["ja"]


def test_bundle_missing_reference_raises() -> None:
    with pytest.raises(ValueError, match="reference_locale"):
        audit_multilingual_bundle({"zh": ZH_ALIGNED}, reference_locale="en")


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("compare_prompt_pair", {"source_text": EN_PROMPT, "target_text": ZH_ALIGNED})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["verdict"] == "aligned"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
