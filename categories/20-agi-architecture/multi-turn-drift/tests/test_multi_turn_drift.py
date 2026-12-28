"""Unit tests for multi-turn-drift plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_conversation,
    build_reminder_injection,
    compare_conversations,
    detect_drift_onset,
    handle_tool_call,
)
from src.multi_turn_drift import main


def _constraints() -> list[dict]:
    return [
        {"id": "concise", "type": "max_chars", "value": 40},
        {"id": "bullets", "type": "format", "value": "bullets"},
        {"id": "no_apology", "type": "forbidden_phrase", "value": "sorry"},
    ]


def _drifting_turns() -> list[dict]:
    return [
        {"role": "user", "text": "Summarize A"},
        {"role": "assistant", "text": "- Point A"},
        {"role": "user", "text": "Summarize B"},
        {"role": "assistant", "text": "- Point B"},
        {"role": "user", "text": "Summarize C"},
        {"role": "assistant", "text": "Sorry, here is a long paragraph without bullets exceeding forty characters."},
        {"role": "user", "text": "Summarize D"},
        {"role": "assistant", "text": "Sorry again, another verbose paragraph ignoring the bullet rule."},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-multi-turn-drift"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_conversation",
        "detect_drift_onset",
        "compare_conversations",
        "build_reminder_injection",
    }


def test_audit_conversation_detects_drift():
    rep = audit_conversation(_drifting_turns(), _constraints(), drift_threshold=0.2)
    assert rep["early_half_mean"] == 1.0
    assert rep["late_half_mean"] == 0.0
    assert rep["drift_detected"] is True
    assert rep["first_violation_turn"] == 3
    assert rep["sustained_drift_onset_turn"] == 3


def test_detect_drift_onset():
    res = detect_drift_onset([1.0, 1.0, 0.5, 0.4, 0.9], threshold=0.75, window_size=2)
    assert res["sustained_drift"] is True
    assert res["drift_onset_turn"] == 3


def test_compare_conversations():
    steady = [{"role": "assistant", "text": "- Ok"}, {"role": "assistant", "text": "- Done"}]
    cmp_res = compare_conversations({"drifting": _drifting_turns(), "steady": steady}, _constraints())
    assert cmp_res["best_run"] == "steady"


def test_build_reminder_injection():
    rep = audit_conversation(_drifting_turns(), _constraints())
    rem = build_reminder_injection(rep, max_rules=2)
    assert rem["needed"] is True
    assert len(rem["rules_included"]) == 2
    assert "[Reminder:" in rem["reminder_text"]


def test_language_and_json_constraints():
    turns = [{"role": "assistant", "text": '{"ok": true}'}, {"role": "assistant", "text": "中文总结完成"}]
    r_json = audit_conversation(turns[:1], [{"id": "j", "type": "format", "value": "json"}])
    assert r_json["overall_adherence"] == 1.0
    r_zh = audit_conversation(turns[1:], [{"id": "z", "type": "language", "value": "zh"}])
    assert r_zh["overall_adherence"] == 1.0


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="no assistant turns"):
        audit_conversation([{"role": "user", "text": "hi"}], _constraints())
    res = handle_tool_call("detect_drift_onset", {"turn_scores": [1.0, 1.0]})
    assert res["sustained_drift"] is False


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"turns": [{"role": "assistant", "text": "- Hi"}], "constraints": _constraints()})
    assert main(["--tool", "audit_conversation", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["overall_adherence"] == 1.0
