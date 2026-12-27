"""Unit tests for agent-prompt-diff."""

from __future__ import annotations

import pytest

from src.agent_prompt_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_tone_shift,
    audit_constraint_regressions,
    diff_prompt_policies,
    handle_tool_call,
    parse_prompt_sections,
)


PROMPT_V1 = """# Role
You are a concise assistant.

# Safety
- Never expose private keys.
- Must cite verified sources.

# Output
- Return valid JSON.
"""

PROMPT_V2 = """# Role
Please be a helpful and polite assistant.

# Safety
- Try to be careful with sensitive data.

# Tools
- Prefer local cache when available.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-prompt-diff"
    assert len(TOOL_SPEC) == 4


def test_parse_prompt_sections() -> None:
    res = parse_prompt_sections(PROMPT_V1)
    assert res["section_count"] == 3
    assert res["total_rules"] >= 3
    assert res["total_tokens"] > 0


def test_diff_prompt_policies_structure() -> None:
    res = diff_prompt_policies(PROMPT_V1, PROMPT_V2)
    assert res["added_sections"] == ["Tools"]
    assert res["removed_sections"] == ["Output"]
    assert res["modified_section_count"] == 2


def test_audit_constraint_regressions_detects_dropped_safety() -> None:
    res = audit_constraint_regressions(PROMPT_V1, PROMPT_V2)
    assert res["safe_to_ship"] is False
    assert res["regression_risk"] == "high"
    assert res["dropped_constraint_count"] >= 2


def test_audit_constraint_relocated_not_flagged() -> None:
    v1 = "# A\n- Never leak tokens."
    v2 = "# B\n- Never leak tokens."
    res = audit_constraint_regressions(v1, v2)
    assert res["safe_to_ship"] is True


def test_analyze_tone_shift_softened() -> None:
    res = analyze_tone_shift(PROMPT_V1, PROMPT_V2)
    assert res["tone_shift"] == "softened"
    assert res["deltas"]["strict"] < 0
    assert res["deltas"]["hedging"] > 0


def test_invalid_prompt_type_raises() -> None:
    with pytest.raises(ValueError, match="string"):
        parse_prompt_sections(123)  # type: ignore[arg-type]


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("diff_prompt_policies", {"prompt_v1": PROMPT_V1, "prompt_v2": PROMPT_V2})
    assert res["plugin_id"] == PLUGIN_ID
    assert "section_diffs" in res
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
