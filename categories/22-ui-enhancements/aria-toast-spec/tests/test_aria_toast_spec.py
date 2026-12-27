import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_notification_spec,
    audit_toast_stack_policy,
    handle_tool_call,
    recommend_dismiss_timing,
    render_accessible_toast_html,
)
from src.aria_toast_spec import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-aria-toast-spec"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_notification_spec",
        "recommend_dismiss_timing",
        "audit_toast_stack_policy",
        "render_accessible_toast_html",
    }


def test_audit_notification_spec_valid():
    specs = [
        {
            "id": "ok-save",
            "kind": "toast",
            "severity": "success",
            "message": "Saved successfully.",
            "duration_ms": 5000,
            "pause_on_hover": True,
            "pause_on_focus": True,
            "dismissible": True,
            "escape_to_close": True,
            "role": "status",
            "aria_live": "polite",
        },
        {
            "id": "err-net",
            "kind": "banner",
            "severity": "error",
            "message": "Upload failed.",
            "persistent": True,
            "dismissible": True,
            "escape_to_close": True,
            "role": "alert",
            "aria_live": "assertive",
        },
    ]
    res = audit_notification_spec(specs)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0


def test_audit_notification_spec_flags_violations():
    specs = [
        {
            "id": "bad-toast",
            "severity": "info",
            "message": "Deleted item",
            "duration_ms": 2000,
            "has_action": True,
            "role": "alert",
            "aria_live": "assertive",
            "steals_focus": True,
            "dismissible": True,
        },
        {
            "id": "bad-err",
            "severity": "error",
            "message": "Boom",
            "duration_ms": 4000,
            "role": "status",
            "aria_live": "polite",
        },
    ]
    res = audit_notification_spec(specs)
    rules = {i["rule"] for i in res["issues"]}
    assert "duration-too-short" in rules
    assert "missing-pause-on-hover" in rules
    assert "missing-pause-on-focus" in rules
    assert "non-urgent-assertive-abuse" in rules
    assert "toast-steals-focus" in rules
    assert "missing-escape-dismiss" in rules
    assert "error-auto-dismiss" in rules
    assert "urgent-alert-too-quiet" in rules
    assert res["summary"]["passed"] is False


def test_recommend_dismiss_timing():
    short = recommend_dismiss_timing("Saved", has_action=False, severity="success")
    assert short["recommended_ms"] >= 5000
    assert short["persistent"] is False

    act = recommend_dismiss_timing("Item archived successfully to folder", has_action=True, severity="info")
    assert act["recommended_ms"] > short["recommended_ms"]

    err = recommend_dismiss_timing("Save failed", severity="critical")
    assert err["persistent"] is True
    assert err["recommended_role"] == "alert"


def test_audit_toast_stack_policy():
    bad = audit_toast_stack_policy({"max_visible": 6})
    rules = {i["rule"] for i in bad["issues"]}
    assert "stack-too-tall" in rules
    assert "stack-missing-dedup" in rules
    assert "stack-missing-reduced-motion" in rules
    assert "stack-no-hotkey" in rules

    good = audit_toast_stack_policy({
        "max_visible": 3,
        "deduplicate": True,
        "respect_reduced_motion": True,
        "focus_region_hotkey": True,
    })
    assert good["summary"]["warnings"] == 0
    assert good["summary"]["passed"] is True


def test_render_accessible_toast_html_zero_cdn():
    res = render_accessible_toast_html("File <b>saved</b>", severity="error", action_label="Retry")
    assert res["role"] == "alert"
    assert res["aria_live"] == "assertive"
    assert "File &lt;b&gt;saved&lt;/b&gt;" in res["html"]
    assert "Retry" in res["html"]
    assert "https://" not in res["html"]


def test_handle_tool_call_and_errors():
    out = handle_tool_call("recommend_dismiss_timing", {"message": "Done"})
    assert out["recommended_ms"] >= 5000

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="severity must be"):
        recommend_dismiss_timing("Hi", severity="loud")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "render_accessible_toast_html",
        "--args",
        json.dumps({"message": "Synced", "severity": "success"}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["role"] == "status"
