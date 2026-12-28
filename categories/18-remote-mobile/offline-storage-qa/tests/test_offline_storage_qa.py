"""Unit tests for offline-storage-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_storage_quota,
    handle_tool_call,
    plan_quota_recovery,
    simulate_eviction_policy,
    validate_schema_migrations,
)
from src.offline_storage_qa import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-offline-storage-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_storage_quota",
        "simulate_eviction_policy",
        "validate_schema_migrations",
        "plan_quota_recovery",
    }


def test_audit_storage_quota_utf16_overhead() -> None:
    res = audit_storage_quota(
        "localstorage",
        [{"name": "cache", "bytes": 3_000_000}],  # 6MB effective > 5MB cap
    )
    assert res["passed"] is False
    assert res["status"] == "exceeded"
    assert res["overhead_factor"] == 2.0


def test_audit_storage_quota_ok() -> None:
    res = audit_storage_quota("indexeddb", [{"name": "docs", "bytes": 5_000_000}])
    assert res["passed"] is True
    assert res["status"] == "ok"


def test_simulate_eviction_policy_lru_and_lfu() -> None:
    events = [
        {"key": "a", "bytes": 10, "ts": 1, "op": "put"},
        {"key": "b", "bytes": 10, "ts": 2, "op": "put"},
        {"key": "a", "bytes": 10, "ts": 3, "op": "get"},
        {"key": "c", "bytes": 10, "ts": 4, "op": "put"},
        {"key": "a", "bytes": 10, "ts": 5, "op": "get"},
    ]
    lru = simulate_eviction_policy("lru", capacity_bytes=20, events=events)
    assert lru["hits"] == 2
    assert lru["evictions"] == 1
    assert lru["remaining_entries"] == 2

    lfu = simulate_eviction_policy("lfu", capacity_bytes=20, events=events)
    assert lfu["hits"] == 2
    assert lfu["evictions"] == 1


def test_simulate_eviction_policy_ttl_expiry() -> None:
    events = [
        {"key": "x", "bytes": 10, "ts": 0, "op": "put"},
        {"key": "x", "bytes": 10, "ts": 500, "op": "get"},
    ]
    res = simulate_eviction_policy("ttl", capacity_bytes=20, events=events, ttl_seconds=300)
    assert res["expired_evictions"] == 1
    assert res["hits"] == 0


def test_validate_schema_migrations_valid_and_gap() -> None:
    ok = validate_schema_migrations(
        1,
        3,
        [
            {"from_version": 1, "to_version": 2, "idempotent": True, "has_rollback": True},
            {"from_version": 2, "to_version": 3, "idempotent": True, "has_rollback": True},
        ],
    )
    assert ok["valid"] is True
    assert ok["migration_path"] == [1, 2, 3]

    gap = validate_schema_migrations(1, 4, [{"from_version": 1, "to_version": 2}])
    assert gap["valid"] is False
    assert any(f["rule_id"] == "OSQ-MIG-006" for f in gap["findings"])


def test_plan_quota_recovery_prioritizes_low_priority() -> None:
    stores = [
        {"name": "session", "bytes": 1_000_000, "priority": "critical", "evictable": False},
        {"name": "thumbs", "bytes": 3_000_000, "priority": "low", "evictable": True},
        {"name": "drafts", "bytes": 2_000_000, "priority": "high", "evictable": True},
    ]
    plan = plan_quota_recovery("indexeddb", stores, target_free_pct=50.0, quota_bytes_override=6_000_000)
    assert plan["recovery_needed"] is True
    assert plan["sufficient"] is True
    assert plan["steps"][0]["store"] == "thumbs"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_storage_quota", {"engine": "cache_api", "stores": [{"name": "a", "bytes": 1000}]})
    assert res["status"] == "ok"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
