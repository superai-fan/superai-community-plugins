"""Unit tests for runbook-drill-gen plugin."""

from __future__ import annotations

import json

import pytest

from src.runbook_drill_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_inject_timeline,
    generate_drill_script,
    handle_tool_call,
    main,
    render_drill_markdown,
    score_drill_debrief,
)


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-runbook-drill-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_drill_script",
        "build_inject_timeline",
        "score_drill_debrief",
        "render_drill_markdown",
    }


def test_generate_drill_script() -> None:
    script = generate_drill_script("CheckoutAPI", scenario="dependency_outage", dependencies=["LedgerDB"])
    assert script["severity"] == "SEV-1"
    assert script["target_dependency"] == "LedgerDB"
    assert len(script["observer_checklist"]) == 5
    assert len(script["timeline"]) == 6


def test_build_inject_timeline_monotonic() -> None:
    tl = build_inject_timeline("AuthSvc", scenario="latency_spike", duration_minutes=60)
    mins = [ev["minute"] for ev in tl["events"]]
    assert mins == sorted(mins)
    assert mins[-1] == 60


def test_build_inject_timeline_invalid_args() -> None:
    with pytest.raises(ValueError, match="Unsupported scenario"):
        build_inject_timeline("Svc", scenario="meteor")
    with pytest.raises(ValueError, match="at least 15"):
        build_inject_timeline("Svc", duration_minutes=5)


def test_score_drill_debrief_perfect_and_gaps() -> None:
    perf = score_drill_debrief(3, 8, 20, 10, 5, 5)
    assert perf["score"] == 100.0
    assert perf["grade"] == "A"
    assert perf["improvement_actions"] == []

    weak = score_drill_debrief(15, 25, 60, 30, 2, 5)
    assert weak["score"] < 60
    assert weak["grade"] == "D"
    assert len(weak["improvement_actions"]) == 5


def test_score_drill_debrief_invalid_checklist() -> None:
    with pytest.raises(ValueError, match="Invalid checklist"):
        score_drill_debrief(3, 5, 15, 10, 6, 5)


def test_render_drill_markdown() -> None:
    out = render_drill_markdown("Billing", scenario="bad_deploy", duration_minutes=30)
    md = out["markdown"]
    assert "# GameDay:" in md
    assert "## Inject Timeline" in md
    assert "## Observer Checklist" in md


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("generate_drill_script", {"service_name": "Search"})
    assert out["service_name"] == "Search"
