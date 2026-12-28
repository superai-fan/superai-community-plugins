"""Unit tests for finops-tag-drift."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_remediation_checklist,
    detect_tag_drift,
    evaluate_tag_policy,
    handle_tool_call,
    summarize_unallocated_risk,
)
from src.finops_tag_drift import main


def _resources() -> list[dict]:
    return [
        {
            "id": "r1",
            "provider": "cloud-a",
            "monthly_cost_usd": 600,
            "tags": {"owner": "alice@example.com", "env": "prod", "cost_center": "cc-101"},
        },
        {
            "id": "r2",
            "provider": "cloud-a",
            "monthly_cost_usd": 300,
            "tags": {"owner": "bad-email", "env": "qa", "cost_center": "cc-101"},
        },
        {
            "id": "r3",
            "provider": "cloud-b",
            "monthly_cost_usd": 100,
            "tags": {},
        },
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-finops-tag-drift"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "evaluate_tag_policy",
        "detect_tag_drift",
        "summarize_unallocated_risk",
        "build_remediation_checklist",
    }


def test_evaluate_tag_policy_regex_and_enum():
    res = evaluate_tag_policy(_resources())
    assert res["compliant_resources"] == 1
    assert res["unallocated_risk_spend_usd"] == pytest.approx(400.0)
    assert res["spend_compliance_pct"] == pytest.approx(60.0)


def test_detect_tag_drift_removed_mutated_and_new():
    base = [
        {"id": "r1", "monthly_cost_usd": 100, "tags": {"env": "prod", "owner": "a@example.com"}},
    ]
    curr = [
        {"id": "r1", "monthly_cost_usd": 100, "tags": {"env": "staging"}},
        {"id": "r2", "monthly_cost_usd": 50, "tags": {}},
    ]
    drift = detect_tag_drift(base, curr)
    assert drift["counts"]["tag_removed"] == 1
    assert drift["counts"]["tag_mutated"] == 1
    assert drift["counts"]["new_untagged_resource"] == 1


def test_detect_tag_drift_tracked_keys_filter():
    base = [{"id": "r1", "tags": {"env": "prod", "temp": "1"}}]
    curr = [{"id": "r1", "tags": {"env": "prod", "temp": "2"}}]
    drift = detect_tag_drift(base, curr, tracked_keys=["env"])
    assert drift["drift_count"] == 0


def test_summarize_unallocated_risk():
    res = summarize_unallocated_risk(_resources(), group_by="provider")
    assert res["total_unallocated_usd"] == pytest.approx(400.0)
    assert res["buckets"][0]["group"] == "cloud-a"
    assert res["buckets"][0]["unallocated_spend_usd"] == pytest.approx(300.0)


def test_build_remediation_checklist_and_dispatch():
    chk = handle_tool_call("build_remediation_checklist", {"resources": _resources(), "top_n": 1})
    assert chk["total_violations"] == 2
    assert chk["checklist_count"] == 1
    assert chk["actions"][0]["resource_id"] == "r2"


def test_all_compliant_edge_case():
    res = evaluate_tag_policy([_resources()[0]])
    assert res["violation_count"] == 0
    assert res["spend_compliance_pct"] == pytest.approx(100.0)


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        evaluate_tag_policy([])
    with pytest.raises(ValueError):
        evaluate_tag_policy(_resources(), policy=[{"missing_key": True}])
    with pytest.raises(ValueError):
        detect_tag_drift("bad", [])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
