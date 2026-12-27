"""Unit tests for cdn-origin-shield."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_purge_blast_radius,
    audit_cache_key_bloat,
    handle_tool_call,
    model_origin_shield,
    plan_batched_purge,
)
from src.cdn_origin_shield import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cdn-origin-shield"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_cache_key_bloat",
        "analyze_purge_blast_radius",
        "model_origin_shield",
        "plan_batched_purge",
    }


def test_audit_cache_key_bloat_tracking_and_reduction() -> None:
    params = [
        {"name": "lang", "cardinality": 4},
        {"name": "utm_source", "cardinality": 10},
        {"name": "fbclid", "cardinality": 50},
    ]
    res = audit_cache_key_bloat(params, max_multiplier=20)
    assert res["passed"] is False
    assert res["raw_variant_multiplier"] == 2000
    assert res["clean_variant_multiplier"] == 4
    assert res["variant_reduction_pct"] == 99.8
    assert set(res["strip_candidates"]) == {"utm_source", "fbclid"}


def test_audit_cache_key_bloat_clean() -> None:
    res = audit_cache_key_bloat([{"name": "lang", "cardinality": 3}], max_multiplier=10)
    assert res["passed"] is True
    assert res["raw_variant_multiplier"] == 3


def test_analyze_purge_blast_radius() -> None:
    objs = [
        {"id": "p1", "bytes": 1000, "tags": ["all-pages", "product-1"]},
        {"id": "p2", "bytes": 1000, "tags": ["all-pages", "product-2"]},
        {"id": "p3", "bytes": 2000, "tags": ["all-pages", "home"]},
    ]
    res = analyze_purge_blast_radius(objs, broad_pct_threshold=50.0)
    assert res["total_objects"] == 3
    assert res["broad_keys"] == ["all-pages"]
    assert res["keys"][0]["bytes_invalidated"] == 4000


def test_model_origin_shield_savings() -> None:
    res = model_origin_shield(edge_pops=24, shield_regions=2, origin_rps_per_pop=10.0, shield_hit_ratio=0.7, collapse_savings_ratio=0.2)
    assert res["fan_in_ratio"] == 12.0
    assert res["direct_origin_rps"] == 240.0
    assert res["shielded_origin_rps"] == 57.6
    assert res["origin_reduction_pct"] == 76.0


def test_plan_batched_purge_dedup_and_priority() -> None:
    keys = [
        {"key": "bulk-1", "priority": "low"},
        {"key": "home", "priority": "high"},
        {"key": "home", "priority": "high"},
        {"key": "nav", "priority": "normal"},
    ]
    plan = plan_batched_purge(keys, keys_per_wave=2, wave_interval_sec=3)
    assert plan["unique_key_count"] == 3
    assert plan["deduped_count"] == 1
    assert plan["wave_count"] == 2
    assert plan["waves"][0]["keys"][0] == "home"
    assert plan["total_duration_sec"] == 3


def test_empty_objects_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        analyze_purge_blast_radius([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("model_origin_shield", {"edge_pops": 10, "shield_regions": 2, "origin_rps_per_pop": 5.0})
    assert res["fan_in_ratio"] == 5.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
