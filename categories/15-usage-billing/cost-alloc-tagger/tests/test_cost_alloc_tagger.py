"""Unit tests for cost-alloc-tagger."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_shared_costs,
    audit_tag_compliance,
    generate_showback_report,
    handle_tool_call,
    suggest_tag_backfill,
)
from src.cost_alloc_tagger import main


def _sample_records() -> list[dict]:
    return [
        {"resource": "chat-api", "cost_usd": 600.0, "tags": {"team": "ai", "env": "prod", "project": "assistant"}},
        {"resource": "search-idx", "cost_usd": 200.0, "tags": {"team": "data", "env": "prod", "project": "rag"}},
        {"resource": "gpu-cluster-shared", "cost_usd": 200.0, "tags": {"team": "shared", "env": "prod", "project": "platform"}},
        {"resource": "adhoc-ml-job", "cost_usd": 100.0, "tags": {"env": "sandbox"}},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-cost-alloc-tagger"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_tag_compliance",
        "allocate_shared_costs",
        "suggest_tag_backfill",
        "generate_showback_report",
    }


def test_audit_tag_compliance_missing_and_taxonomy():
    res = audit_tag_compliance(
        _sample_records(),
        required_tags=["team", "env", "project"],
        allowed_values={"env": ["prod", "staging", "dev"]},
    )
    assert res["records_audited"] == 4
    assert res["compliant_records"] == 3
    assert res["non_compliant_spend_usd"] == pytest.approx(100.0)
    assert res["invalid_count_by_tag"]["env"] == 1
    assert res["missing_spend_by_tag_usd"]["team"] == pytest.approx(100.0)


def test_allocate_shared_costs_proportional_exact_sum():
    recs = _sample_records()[:3]  # 600 ai, 200 data, 200 shared = 1000 total
    res = allocate_shared_costs(recs, strategy="proportional_direct")
    assert res["shared_pool_usd"] == pytest.approx(200.0)
    assert res["allocations"]["ai"]["allocated_shared_usd"] == pytest.approx(150.0)
    assert res["allocations"]["data"]["allocated_shared_usd"] == pytest.approx(50.0)
    total_allocated = sum(v["total_usd"] for v in res["allocations"].values())
    assert total_allocated == pytest.approx(1000.0)


def test_allocate_shared_costs_even_and_custom_weights():
    recs = _sample_records()[:3]
    even = allocate_shared_costs(recs, strategy="even")
    assert even["allocations"]["ai"]["allocated_shared_usd"] == pytest.approx(100.0)
    assert even["allocations"]["data"]["allocated_shared_usd"] == pytest.approx(100.0)

    custom = allocate_shared_costs(recs, strategy="custom_weights", custom_weights={"ai": 1, "data": 3})
    assert custom["allocations"]["ai"]["allocated_shared_usd"] == pytest.approx(50.0)
    assert custom["allocations"]["data"]["allocated_shared_usd"] == pytest.approx(150.0)


def test_suggest_tag_backfill():
    rules = [{"match": "ml-job", "tags": {"team": "research", "project": "experiments"}}]
    res = suggest_tag_backfill(_sample_records(), rules=rules)
    assert res["suggestion_count"] == 1
    assert res["remediable_spend_usd"] == pytest.approx(100.0)
    assert res["suggestions"][0]["suggested_tags"]["team"] == "research"


def test_generate_showback_report_and_dispatch():
    report = handle_tool_call("generate_showback_report", {"records": _sample_records()})
    assert report["compliance"]["total_spend_usd"] == pytest.approx(1100.0)
    assert report["spend_by_env_usd"]["prod"] == pytest.approx(1000.0)
    assert report["spend_by_env_usd"]["sandbox"] == pytest.approx(100.0)


def test_all_shared_unallocated_edge_case():
    recs = [{"resource": "nat-gw", "cost_usd": 50.0, "tags": {"team": "shared"}}]
    res = allocate_shared_costs(recs)
    assert res["unallocated_usd"] == pytest.approx(50.0)
    assert res["allocations"] == {}


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        audit_tag_compliance([])
    with pytest.raises(ValueError):
        allocate_shared_costs(_sample_records(), strategy="bogus")
    with pytest.raises(ValueError):
        allocate_shared_costs(_sample_records(), strategy="custom_weights")
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
