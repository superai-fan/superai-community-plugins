"""Tests for state-diff-replay plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import state_diff_replay as mod


def _sample_events() -> list[dict]:
    return [
        {"id": "e1", "version": 1, "op": "set", "key": "balance", "value": 100},
        {"id": "e2", "version": 2, "op": "set", "key": "status", "value": "active"},
        {"id": "e3", "version": 3, "op": "increment", "key": "balance", "value": -30},
        {"id": "e4", "version": 4, "op": "append", "key": "tags", "value": "vip"},
        {"id": "e5", "version": 5, "op": "merge", "key": "meta", "value": {"tier": 2}},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-state-diff-replay"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_replay_events_and_snapshots() -> None:
    res = mod.replay_events(_sample_events(), snapshot_every=2)
    assert res["version"] == 5
    assert res["state"]["balance"] == 70
    assert res["state"]["tags"] == ["vip"]
    assert res["state"]["meta"] == {"tier": 2}
    assert len(res["snapshots"]) == 2


def test_replay_invariants_detect_violation() -> None:
    events = [{"version": 1, "op": "set", "key": "balance", "value": -5}]
    res = mod.replay_events(events, invariants={"non_negative": ["balance"], "required_keys": ["status"]})
    assert len(res["invariant_violations"]) == 2


def test_time_travel_uses_nearest_snapshot() -> None:
    snaps = [{"version": 2, "state": {"balance": 100, "status": "active"}}]
    tt = mod.time_travel_at(_sample_events(), target_version=3, snapshots=snaps)
    assert tt["used_snapshot_version"] == 2
    assert tt["delta_events_replayed"] == 1
    assert tt["state"]["balance"] == 70


def test_diff_revisions() -> None:
    diff = mod.diff_revisions({"a": 1, "b": 2}, {"b": 3, "c": 4})
    assert diff["identical"] is False
    assert diff["added"] == {"c": 4}
    assert diff["removed"] == {"a": 1}
    assert diff["changed"] == {"b": {"before": 2, "after": 3}}


def test_verify_event_stream_gaps_and_dups() -> None:
    evs = [
        {"id": "a", "version": 1, "op": "set", "key": "x", "value": 1},
        {"id": "a", "version": 3, "op": "set", "key": "x", "value": 2},
    ]
    ver = mod.verify_event_stream(evs)
    assert ver["valid"] is False
    assert ver["gaps"] == [{"from": 2, "to": 2}]


def test_compact_snapshot() -> None:
    evs = [{"version": i, "op": "set", "key": "val", "value": i} for i in range(1, 11)]
    comp = mod.compact_snapshot(evs, up_to_version=8)
    assert comp["version"] == 8
    assert comp["compacted_events"] == 8
    assert comp["state"] == {"val": 8}
    assert comp["size_ratio"] < 0.2


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("replay_events", {"events": [{"version": 2, "op": "set", "key": "a", "value": 1}, {"version": 1, "op": "set", "key": "a", "value": 2}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"events": _sample_events()})
    assert mod.main(["--tool", "replay_events", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "replay_events", "--args", "{bad"]) == 2
