"""Unit tests for superai-stepper-state-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_stepper_states,
    compute_stepper_progress,
    handle_tool_call,
    render_stepper_html,
    transition_stepper,
)
from src.stepper_state_qa import main


def _sample_steps() -> list[dict]:
    return [
        {"id": "cart", "label": "Cart", "state": "complete", "editable": True},
        {"id": "coupon", "label": "Coupon", "state": "current", "optional": True},
        {"id": "pay", "label": "Payment", "state": "upcoming"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-stepper-state-qa"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_stepper_states",
        "transition_stepper",
        "compute_stepper_progress",
        "render_stepper_html",
    ]


def test_audit_stepper_states_valid_and_invalid() -> None:
    assert audit_stepper_states(_sample_steps(), linear=True)["valid"] is True

    bad = [
        {"id": "a", "state": "upcoming"},
        {"id": "a", "state": "current"},
        {"id": "b", "state": "current"},
        {"id": "c", "state": "skipped", "optional": False},
    ]
    res = audit_stepper_states(bad, linear=True)
    rules = {i["rule"] for i in res["issues"]}
    assert res["valid"] is False
    assert {"duplicate-step-id", "multiple-current-steps", "required-step-skipped"} <= rules


def test_transition_stepper_next_back_skip_and_jump_rules() -> None:
    skipped = transition_stepper(_sample_steps(), "skip")
    assert skipped["current_step"] == "pay"
    assert skipped["steps"][1]["state"] == "skipped"

    back = transition_stepper(_sample_steps(), "back")
    assert back["current_step"] == "cart"

    with pytest.raises(ValueError, match="linear|Linear"):
        transition_stepper(_sample_steps(), "jump", target_id="pay", linear=True)


def test_transition_required_skip_blocked() -> None:
    steps = [{"id": "req", "state": "current", "optional": False}, {"id": "end", "state": "upcoming"}]
    with pytest.raises(ValueError, match="cannot be skipped"):
        transition_stepper(steps, "skip")


def test_compute_stepper_progress() -> None:
    res = compute_stepper_progress(_sample_steps())
    assert res["total_steps"] == 3
    assert res["completed_or_skipped"] == 1
    assert res["remaining_required"] == 1
    assert "Step 2 of 3" in res["aria_en"]
    assert "第 2/3 步" in res["aria_zh"]


def test_render_stepper_html_aria_and_zero_cdn() -> None:
    steps = _sample_steps()
    steps[1]["label"] = "<b>Coupon</b>"
    res = render_stepper_html(steps, linear=True)
    markup = res["html"]
    assert 'aria-current="step"' in markup
    assert "&lt;b&gt;Coupon&lt;/b&gt;" in markup
    assert "disabled" in markup
    assert "https://" not in markup


def test_empty_steps_error() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_stepper_states([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_stepper_progress", {"steps": _sample_steps()})
    assert res["total_steps"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
