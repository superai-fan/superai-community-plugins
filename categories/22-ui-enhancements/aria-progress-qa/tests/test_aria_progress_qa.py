import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_range_widgets_aria,
    compute_percent_valuetext,
    extract_range_widgets,
    generate_accessible_range_html,
    handle_tool_call,
)
from src.aria_progress_qa import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-aria-progress-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_range_widgets",
        "audit_range_widgets_aria",
        "generate_accessible_range_html",
        "compute_percent_valuetext",
    }


def test_extract_range_widgets():
    markup = """
    <div role="progressbar" aria-label="Upload" aria-valuemin="0" aria-valuemax="100" aria-valuenow="55"></div>
    <meter id="m1" min="0" max="10" value="7"></meter>
    <label for="m1">Disk</label>
    <input type="range" id="r1" aria-label="Volume" min="0" max="100" value="30">
    """
    res = extract_range_widgets(markup)
    assert res["count"] == 3
    kinds = [w["kind"] for w in res["widgets"]]
    assert kinds == ["progressbar", "meter", "slider"]
    assert all(w["has_accessible_name"] for w in res["widgets"])


def test_audit_range_widgets_valid():
    ok = """
    <div role="progressbar" aria-label="Sync" aria-valuemin="0" aria-valuemax="100" aria-valuenow="40"></div>
    <div role="slider" aria-label="Zoom" tabindex="0" aria-valuemin="50" aria-valuemax="200" aria-valuenow="100" aria-orientation="horizontal"></div>
    """
    res = audit_range_widgets_aria(ok)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0


def test_audit_range_widgets_catches_errors():
    bad = """
    <div role="slider" aria-valuemin="100" aria-valuemax="50" aria-valuenow="120" aria-orientation="diagonal"></div>
    <div role="meter" aria-label="CPU"></div>
    <div role="progressbar" aria-label="Job" aria-valuemin="0" aria-valuemax="10" aria-valuenow="-2"></div>
    <progress role="progressbar" aria-label="Native" max="100" value="150"></progress>
    """
    res = audit_range_widgets_aria(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "range-missing-label" in rules
    assert "range-inverted-bounds" in rules
    assert "range-above-max" in rules
    assert "slider-not-focusable" in rules
    assert "range-invalid-orientation" in rules
    assert "range-missing-valuenow" in rules
    assert "range-below-min" in rules
    assert "range-redundant-role" in rules
    assert "native-above-max" in rules
    assert res["summary"]["passed"] is False


def test_compute_percent_valuetext():
    p = compute_percent_valuetext(3, 0, 4, unit="steps")
    assert p["percent"] == 75.0
    assert p["aria_valuetext"] == "3 steps of 4 steps (75%)"

    clamped = compute_percent_valuetext(150, 0, 100)
    assert clamped["percent"] == 100.0
    assert clamped["aria_valuetext"] == "100%"


def test_generate_accessible_range_html_roundtrip():
    gen = generate_accessible_range_html("slider", "Brightness", 80, 0, 100, unit="%")
    assert "https://" not in gen["html"]
    audit = audit_range_widgets_aria(gen["html"])
    assert audit["summary"]["passed"] is True
    assert audit["summary"]["warnings"] == 0


def test_handle_tool_call_and_errors():
    out = handle_tool_call("compute_percent_valuetext", {"value": 25})
    assert out["percent"] == 25.0

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})

    with pytest.raises(ValueError, match="strictly less"):
        compute_percent_valuetext(5, 10, 5)


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "generate_accessible_range_html",
        "--args",
        json.dumps({"kind": "meter", "label": "Battery", "value": 65}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["percent"] == 65.0
