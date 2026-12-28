"""Tests for event-sourcing-cqrs plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import event_sourcing_cqrs as mod


def _sample_spec() -> dict:
    return {
        "commands": [{"name": "create_order", "idempotent": True, "idempotency_key": "req_id"}],
        "events": [{"name": "order_created", "version": 1}, {"name": "order_created", "version": 2}],
        "projections": [{"name": "orders_view", "subscribes": ["order_created"], "rebuildable": True}],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert manifest["id"] == mod.PLUGIN_ID == "superai-event-sourcing-cqrs"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_cqrs_spec_valid_and_invalid() -> None:
    ok = mod.validate_cqrs_spec(_sample_spec())
    assert ok["valid"] is True
    assert ok["warnings"] == []

    bad = {"commands": [{"name": "c"}, {"name": "c"}], "events": [], "projections": [{"name": "p", "subscribes": ["missing"]}]}
    res = mod.validate_cqrs_spec(bad)
    assert res["valid"] is False
    assert len(res["errors"]) >= 2


def test_simulate_projection_rebuild_and_parity() -> None:
    events = [
        {"type": "order_created", "id": "o1", "op": "upsert", "data": {"status": "open"}},
        {"type": "order_item", "id": "o1", "op": "sum", "field": "total", "value": 25},
        {"type": "order_item", "id": "o1", "op": "count", "field": "items"},
        {"type": "noise", "id": "n1", "op": "upsert", "data": {"x": 1}},
    ]
    res = mod.simulate_projection_rebuild(
        events,
        subscribed_types=["order_created", "order_item"],
        expected_model={"o1": {"status": "open", "total": 25.0, "items": 1}},
    )
    assert res["parity_ok"] is True
    assert res["events_ignored"] == 1


def test_check_command_idempotency() -> None:
    cmds = [
        {"idempotency_key": "k1", "payload": {"a": 1}},
        {"idempotency_key": "k1", "payload": {"a": 1}},
        {"idempotency_key": "k2", "payload": {"a": 1}},
        {"idempotency_key": "k2", "payload": {"a": 2}},
    ]
    chk = mod.check_command_idempotency(cmds)
    assert chk["safe_duplicate_count"] == 1
    assert chk["conflict_count"] == 1
    assert chk["idempotent_clean"] is False


def test_estimate_read_lag() -> None:
    ok = mod.estimate_read_lag(write_rps=20, projector_rps=100, poll_interval_ms=100)
    assert ok["sustainable"] is True

    bad = mod.estimate_read_lag(write_rps=150, projector_rps=100)
    assert bad["sustainable"] is False
    assert bad["status"] == "falling_behind"


def test_audit_cqrs_architecture() -> None:
    assert mod.audit_cqrs_architecture(_sample_spec())["verdict"] == "pass"


def test_invalid_reducer_rejected() -> None:
    assert mod.handle_tool("simulate_projection_rebuild", {"events": [{"type": "x", "id": "1", "op": "bogus"}]})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"spec": _sample_spec()})
    assert mod.main(["--tool", "audit_cqrs_architecture", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "validate_cqrs_spec", "--args", "{bad"]) == 2
