"""Unit tests for superai-form-flow-metrics."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_form_variants,
    handle_tool_call,
    optimize_form_grouping,
    score_form_friction,
    suggest_input_upgrades,
)
from src.form_flow_metrics import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-form-flow-metrics"
    assert [t["name"] for t in TOOL_SPEC] == [
        "score_form_friction",
        "suggest_input_upgrades",
        "optimize_form_grouping",
        "compare_form_variants",
    ]


def test_score_form_friction_low_and_high() -> None:
    low = score_form_friction([{"name": "email", "type": "email", "required": True, "autocomplete": "email"}], context="signup")
    assert low["abandonment_risk"] == "low"
    assert low["required_ratio"] == 1.0

    heavy_fields = [
        {"name": f"f{i}", "type": "textarea" if i % 2 else "tel", "required": True}
        for i in range(9)
    ]
    high = score_form_friction(heavy_fields, context="signup")
    assert high["abandonment_risk"] in {"high", "critical"}
    assert high["recommendations"]


def test_suggest_input_upgrades() -> None:
    fields = [
        {"name": "user_email", "type": "text"},
        {"name": "mobile_phone", "type": "text"},
        {"name": "tier", "type": "select", "options_count": 3},
        {"name": "country", "type": "select", "options_count": 50},
    ]
    res = suggest_input_upgrades(fields)
    by_field = {s["field"]: s["suggested"] for s in res["suggestions"]}
    assert by_field["user_email"] == "email"
    assert by_field["mobile_phone"] == "tel"
    assert by_field["tier"] == "radio"
    assert by_field["country"] == "combobox"


def test_optimize_form_grouping() -> None:
    fields = [
        {"name": "full_name", "type": "text"},
        {"name": "email", "type": "email"},
        {"name": "postal_code", "type": "text"},
        {"name": "card_number", "type": "text"},
        {"name": "newsletter", "type": "checkbox"},
    ]
    res = optimize_form_grouping(fields)
    sec_names = {s["section"] for s in res["sections"]}
    assert {"identity", "contact", "address", "billing", "preferences"} <= sec_names


def test_compare_form_variants() -> None:
    before = [
        {"name": "email", "type": "text", "required": True},
        {"name": "phone", "type": "tel", "required": True},
        {"name": "bio", "type": "textarea", "required": True},
    ]
    after = [
        {"name": "email", "type": "email", "required": True, "autocomplete": "email"},
    ]
    res = compare_form_variants(before, after, context="signup")
    assert res["improved"] is True
    assert res["delta"]["friction_score"] < 0
    assert res["delta"]["projected_completion_lift_pct"] > 0


def test_empty_fields_error() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        score_form_friction([])


def test_autocomplete_reduces_friction() -> None:
    raw = score_form_friction([{"name": "email", "type": "email", "required": True}])
    auto = score_form_friction([{"name": "email", "type": "email", "required": True, "autocomplete": "email"}])
    assert auto["friction_score"] < raw["friction_score"]
    assert auto["estimated_seconds"] < raw["estimated_seconds"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("suggest_input_upgrades", {"fields": [{"name": "homepage", "type": "text"}]})
    assert res["upgrade_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
