"""Tests for superai-etl-cdc-merger."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import etl_cdc_merger as mod  # noqa: E402


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == "superai-etl-cdc-merger"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_merge_cdc_stream_with_stale_and_tombstone() -> None:
    snapshot = [{"id": 1, "name": "a", "v": 1}, {"id": 2, "name": "b", "v": 1}]
    events = [
        {"op": "update", "lsn": 10, "key": 1, "after": {"id": 1, "name": "a", "v": 2}},
        {"op": "update", "lsn": 8, "key": 1, "after": {"id": 1, "name": "stale", "v": 0}},
        {"op": "delete", "lsn": 11, "key": 2},
        {"op": "insert", "lsn": 12, "key": 3, "after": {"id": 3, "name": "c", "v": 5}},
    ]
    res = mod.handle_tool("merge_cdc_stream", {"snapshot": snapshot, "events": events, "snapshot_lsn": 5, "include_tombstones": True})
    assert res["ok"] is True
    data = res["result"]
    assert data["skipped_stale_count"] == 1
    assert data["out_of_order_count"] == 1
    assert data["deleted_count"] == 1
    assert data["tombstones"] == [2]
    assert {r["id"]: r["v"] for r in data["rows"]} == {1: 2, 3: 5}


def test_compact_change_log() -> None:
    events = [
        {"op": "insert", "lsn": 1, "key": "a"},
        {"op": "update", "lsn": 3, "key": "a"},
        {"op": "delete", "lsn": 2, "key": "b"},
        {"op": "delete", "lsn": 10, "key": "c"},
    ]
    res = mod.handle_tool("compact_change_log", {"events": events, "tombstone_min_lsn": 5})
    assert res["ok"] is True
    data = res["result"]
    assert data["purged_tombstones"] == 1
    assert data["compacted_events"] == 2


def test_detect_schema_drift() -> None:
    snap = [{"id": 1, "price": 10, "legacy": "x"}]
    evs = [{"op": "insert", "lsn": 1, "key": 2, "after": {"id": 2, "price": "10.5", "currency": "USD"}}]
    res = mod.handle_tool("detect_schema_drift", {"snapshot": snap, "events": evs})
    assert res["ok"] is True
    data = res["result"]
    assert data["drift_detected"] is True
    assert data["added_columns"] == ["currency"]
    assert data["dropped_columns"] == ["legacy"]
    assert data["type_shifts"][0]["column"] == "price"


def test_verify_lsn_continuity() -> None:
    res = mod.handle_tool("verify_lsn_continuity", {"events": [{"lsn": 1}, {"lsn": 3}, {"lsn": 2}, {"lsn": 3}], "start_lsn": 1})
    assert res["ok"] is True
    data = res["result"]
    assert data["clean"] is False
    assert data["duplicate_lsns"] == [3]
    assert len(data["gaps"]) == 1
    assert len(data["regressions"]) == 1


def test_audit_cdc_pipeline() -> None:
    good = mod.handle_tool("audit_cdc_pipeline", {"config": {"lsn_watermark_enabled": True, "tombstone_retention_hours": 72, "schema_drift_guard": True, "dead_letter_enabled": True}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_cdc_pipeline", {"config": {"lsn_watermark_enabled": False, "tombstone_retention_hours": 2}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("merge_cdc_stream", {"snapshot": [{"name": "no_id"}], "events": []})["ok"] is False
    assert mod.handle_tool("merge_cdc_stream", {"snapshot": [], "events": [{"op": "bad", "lsn": 1, "key": 1}]})["ok"] is False
    assert mod.handle_tool("verify_lsn_continuity", {"events": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-etl-cdc-merger"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"events": [{"lsn": 1}, {"lsn": 2}]})
    assert mod.main(["--tool", "verify_lsn_continuity", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "verify_lsn_continuity", "--args", "{bad"]) == 2
