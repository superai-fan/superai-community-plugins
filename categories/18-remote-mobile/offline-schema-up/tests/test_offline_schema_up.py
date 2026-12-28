"""Unit tests for offline-schema-up."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_migration_graph,
    handle_tool_call,
    main,
    plan_migration_path,
    render_migration_runbook_md,
    simulate_record_migration,
)


def _sample_migrations() -> list[dict]:
    return [
        {
            "id": "m-1-2",
            "from": 1,
            "to": 2,
            "reversible": True,
            "ops": [
                {"op": "rename_field", "from": "fullName", "to": "display_name"},
                {"op": "add_field", "field": "role", "default": "member"},
            ],
        },
        {
            "id": "m-2-3",
            "from": 2,
            "to": 3,
            "reversible": False,
            "backup_required": True,
            "ops": [
                {"op": "cast_type", "field": "age", "type": "int"},
                {"op": "drop_field", "field": "legacy_code"},
            ],
        },
    ]


def test_plan_migration_path_multi_hop() -> None:
    res = plan_migration_path(1, 3, _sample_migrations())
    assert res["plugin_id"] == PLUGIN_ID
    assert res["reachable"] is True
    assert res["step_count"] == 2
    assert res["direction"] == "upgrade"
    assert res["destructive_steps"] == ["m-2-3"]


def test_plan_migration_path_noop_and_unreachable() -> None:
    noop = plan_migration_path(2, 2, _sample_migrations())
    assert noop["reachable"] is True
    assert noop["step_count"] == 0

    miss = plan_migration_path(3, 1, _sample_migrations())
    assert miss["reachable"] is False


def test_audit_migration_graph_flags_drop_and_unreachable() -> None:
    bad = [
        {"from": 1, "to": 2, "ops": [{"op": "drop_field", "field": "x"}], "backup_required": False, "reversible": False},
        {"from": 1, "to": 2, "ops": []},
    ]
    res = audit_migration_graph(bad, target_version=3)
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"MIG-001", "MIG-002", "MIG-003", "MIG-004"}.issubset(codes)


def test_simulate_record_migration_transforms_and_hashes() -> None:
    records = [{"fullName": "Alice", "age": "30", "legacy_code": "OLD"}]
    res = simulate_record_migration(1, 3, _sample_migrations(), records)
    assert res["record_count"] == 1
    assert res["records"][0] == {"display_name": "Alice", "age": 30, "role": "member"}
    assert "fullName" in records[0]
    assert len(res["post_hash"]) == 64


def test_simulate_unreachable_raises() -> None:
    with pytest.raises(ValueError):
        simulate_record_migration(3, 1, _sample_migrations(), [])


def test_render_migration_runbook_md_output() -> None:
    out = render_migration_runbook_md(1, 3, _sample_migrations())
    assert out["reachable"] is True
    assert "# Offline Schema Migration Runbook (v1 -> v3)" in out["markdown_runbook"]
    assert "`m-1-2`" in out["markdown_runbook"]


def test_audit_clean_reversible_graph() -> None:
    clean = [{"id": "m1", "from": 1, "to": 2, "reversible": True, "ops": [{"op": "add_field", "field": "ok", "default": True}]}]
    res = audit_migration_graph(clean, target_version=2)
    assert res["status"] == "pass"


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("plan_migration_path", {"from_version": 1, "to_version": 2, "migrations": _sample_migrations()})
    assert out["step_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
