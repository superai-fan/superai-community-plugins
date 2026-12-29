"""Tests for realtime-rtc-kit."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-realtime-rtc-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: realtime-rtc-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_reconnect_heartbeat() -> None:
    good = handle_tool("audit_reconnect_heartbeat", {
        "heartbeat_interval_sec": 25,
        "pong_timeout_sec": 10,
        "exponential_backoff": True,
        "random_jitter": True,
        "graceful_reconnect_hint": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_reconnect_heartbeat", {"exponential_backoff": False, "random_jitter": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_gap_recovery() -> None:
    good = handle_tool("audit_gap_recovery", {
        "monotonic_seq_ids": True,
        "resume_cursor_supported": True,
        "replay_buffer_sec": 120,
        "snapshot_fallback": True,
        "client_dedup_enabled": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_gap_recovery", {"monotonic_seq_ids": False, "resume_cursor_supported": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_backpressure_and_fanout() -> None:
    good = handle_tool("audit_backpressure_and_fanout", {
        "send_buffer_capped": True,
        "slow_consumer_policy": "disconnect_and_resync",
        "presence_throttled": True,
        "max_room_subscribers": 500,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_backpressure_and_fanout", {"send_buffer_capped": False, "slow_consumer_policy": "none"})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_estimate_fanout_bandwidth() -> None:
    res = handle_tool("estimate_fanout_bandwidth", {
        "messages_per_sec": 1024,
        "avg_subscribers_per_msg": 1,
        "avg_payload_bytes": 1008,
        "framing_overhead_bytes": 16,
    })
    assert res["ok"] is True
    assert res["result"]["egress_mb_per_sec"] == 1.0


def test_render_realtime_review() -> None:
    rep = handle_tool("render_realtime_review", {
        "service_name": "collab-ws",
        "reconnect": {"heartbeat_interval_sec": 20, "pong_timeout_sec": 8, "exponential_backoff": True, "random_jitter": True, "graceful_reconnect_hint": True},
        "recovery": {"monotonic_seq_ids": True, "resume_cursor_supported": True, "replay_buffer_sec": 60, "snapshot_fallback": True, "client_dedup_enabled": True},
        "fanout": {"send_buffer_capped": True, "slow_consumer_policy": "coalesce_state", "presence_throttled": True, "max_room_subscribers": 200},
        "bandwidth": {"messages_per_sec": 100, "avg_subscribers_per_msg": 20, "avg_payload_bytes": 256},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("estimate_fanout_bandwidth", {"messages_per_sec": 0, "avg_subscribers_per_msg": 1, "avg_payload_bytes": 10})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"messages_per_sec": 50, "avg_subscribers_per_msg": 10, "avg_payload_bytes": 256})
    assert main(["--tool", "estimate_fanout_bandwidth", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["outbound_deliveries_per_sec"] == 500.0
    assert main(["--tool", "estimate_fanout_bandwidth", "--args", "{bad"]) == 2
