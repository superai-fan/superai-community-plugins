"""Unit tests for pager-handoff-quiz."""

from __future__ import annotations

import json

import pytest

from src.pager_handoff_quiz import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_readiness_scorecard,
    generate_drill_scenario,
    handle_tool_call,
    main,
    score_drill_submission,
    verify_contact_recall,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-pager-handoff-quiz"
    assert [t["name"] for t in TOOL_SPEC] == [
        "generate_drill_scenario",
        "score_drill_submission",
        "verify_contact_recall",
        "build_readiness_scorecard",
    ]


def test_generate_drill_scenario_hides_and_shows_rubric() -> None:
    prompt = generate_drill_scenario("db_pool_exhaustion", include_rubric=False)
    assert "rubric" not in prompt
    assert len(prompt["questions"]) == 5

    full = generate_drill_scenario("db_pool_exhaustion", include_rubric=True)
    assert full["rubric"]["expected_severity"] == "SEV1"


def test_score_drill_submission_perfect_and_partial() -> None:
    perfect = score_drill_submission(
        scenario_id="db_pool_exhaustion",
        responder="alice",
        severity="SEV1",
        escalation="dba-oncall",
        runbook_url="https://docs.example.com/runbooks/db-pool",
        ack_sla_minutes=5,
        first_action="Shed load and terminate idle connections",
    )
    assert perfect["score"] == 100
    assert perfect["passed"] is True
    assert perfect["status"] == "ready"

    weak = score_drill_submission(
        scenario_id="db_pool_exhaustion",
        responder="bob",
        severity="SEV3",
        escalation="someone",
        runbook_url="",
        ack_sla_minutes=30,
        first_action="wait and watch",
    )
    assert weak["score"] == 0
    assert weak["status"] == "retrain"
    assert len(weak["feedback"]) == 5


def test_verify_contact_recall() -> None:
    directory = {"ic": "alice", "dba": "carol", "sec": "dave"}
    recalled = {"ic": "alice", "dba": "eve"}
    res = verify_contact_recall(recalled, directory)
    assert res["matched_count"] == 1
    assert res["mismatch_count"] == 1
    assert res["missing_count"] == 1


def test_build_readiness_scorecard_identifies_weakest_domain() -> None:
    subs = [
        {
            "scenario_id": "db_pool_exhaustion",
            "responder": "alice",
            "severity": "SEV1",
            "escalation": "dba-oncall",
            "runbook_url": "",
            "ack_sla_minutes": 5,
            "first_action": "rollback",
        },
        {
            "scenario_id": "cache_stampede",
            "responder": "bob",
            "severity": "SEV2",
            "escalation": "platform-ic",
            "runbook_url": "",
            "ack_sla_minutes": 10,
            "first_action": "warm cache",
        },
    ]
    card = build_readiness_scorecard(subs)
    assert card["submission_count"] == 2
    assert card["average_score"] == 80.0
    assert card["pass_rate_pct"] == 100.0
    assert card["weakest_domain"] == "runbook_lookup"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown scenario_id"):
        generate_drill_scenario("meteor_strike")
    with pytest.raises(ValueError, match="responder"):
        score_drill_submission("db_pool_exhaustion", responder="")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("generate_drill_scenario", {"scenario_id": "region_outage"})
    assert out["ok"] is True
    assert out["result"]["scenario_id"] == "region_outage"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_scorecard_handled() -> None:
    card = build_readiness_scorecard([])
    assert card["submission_count"] == 0
    assert card["weakest_domain"] is None
