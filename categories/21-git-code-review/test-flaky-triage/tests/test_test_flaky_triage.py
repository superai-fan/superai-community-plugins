"""Unit tests for test_flaky_triage."""

from __future__ import annotations

import json
import pytest

from src.test_flaky_triage import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_flakiness,
    handle_tool_call,
    main,
    parse_junit_xml,
    recommend_quarantine,
    render_flaky_report,
)

XML_RUN_1 = """<testsuite name="ci">
  <testcase classname="suite.auth" name="test_login" time="0.2"/>
  <testcase classname="suite.api" name="test_timeout" time="3.5"><failure message="timeout"/></testcase>
  <testcase classname="suite.db" name="test_broken" time="0.5"><error message="boom"/></testcase>
</testsuite>"""

RUNS = [
    {"run_id": "r1", "junit_xml": XML_RUN_1},
    {"run_id": "r2", "results": [{"id": "suite.auth.test_login", "status": "passed", "duration": 0.2}, {"id": "suite.api.test_timeout", "status": "passed", "duration": 1.1}, {"id": "suite.db.test_broken", "status": "failed", "duration": 0.4}]},
    {"run_id": "r3", "results": [{"id": "suite.auth.test_login", "status": "passed", "duration": 0.2}, {"id": "suite.api.test_timeout", "status": "failed", "duration": 3.2}, {"id": "suite.db.test_broken", "status": "failed", "duration": 0.5}]},
    {"run_id": "r4", "results": [{"id": "suite.auth.test_login", "status": "passed", "duration": 0.2}, {"id": "suite.api.test_timeout", "status": "passed", "duration": 1.0}, {"id": "suite.db.test_broken", "status": "failed", "duration": 0.5}]},
]


def test_parse_junit_xml_outcomes() -> None:
    res = parse_junit_xml(XML_RUN_1)
    assert res["total"] == 3
    assert res["passed"] == 1
    assert res["failed"] == 2
    assert res["cases"][1]["message"] == "timeout"


def test_analyze_flakiness_classifies_all_three() -> None:
    res = analyze_flakiness(RUNS)
    assert res["flaky_count"] == 1
    assert res["broken_count"] == 1
    by_id = {t["id"]: t for t in res["tests"]}
    assert by_id["suite.auth.test_login"]["classification"] == "stable_pass"
    assert by_id["suite.api.test_timeout"]["classification"] == "flaky"
    assert by_id["suite.api.test_timeout"]["flips"] == 3
    assert by_id["suite.db.test_broken"]["classification"] == "consistently_failing"
    assert res["stability_trend"] == "improving"


def test_recommend_quarantine_selects_flaky_only() -> None:
    res = recommend_quarantine(RUNS, min_flips=2, min_fail_rate=0.2)
    assert res["quarantine_count"] == 1
    assert res["candidates"][0]["id"] == "suite.api.test_timeout"
    assert res["candidates"][0]["priority"] == "high"


def test_render_flaky_report_markdown() -> None:
    res = render_flaky_report(RUNS)
    assert "## CI Flaky-Test Triage Report" in res["markdown"]
    assert "suite.api.test_timeout" in res["markdown"]
    assert "Quarantine Candidates" in res["markdown"]


def test_all_stable_no_quarantine() -> None:
    stable_runs = [
        {"run_id": "1", "results": [{"id": "t1", "status": "passed"}]},
        {"run_id": "2", "results": [{"id": "t1", "status": "passed"}]},
    ]
    res = render_flaky_report(stable_runs)
    assert res["quarantine"]["quarantine_count"] == 0
    assert "No flaky tests" in res["markdown"]


def test_invalid_xml_and_empty_runs() -> None:
    with pytest.raises(ValueError, match="Invalid JUnit XML"):
        parse_junit_xml("<testsuite><unclosed>")
    with pytest.raises(ValueError):
        analyze_flakiness([])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_skipped_tests_excluded_from_pass_rate() -> None:
    runs = [{"run_id": "1", "results": [{"id": "t1", "status": "passed"}, {"id": "t2", "status": "skipped"}]}]
    res = analyze_flakiness(runs)
    assert res["run_pass_rates"][0]["pass_rate_pct"] == 100.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-test-flaky-triage"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("parse_junit_xml", {"xml_text": XML_RUN_1})
    assert out["total"] == 3

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
