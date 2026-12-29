"""Tests for registry-audit-log."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_EVENTS = [
    {"event": "publish", "plugin_id": "p-alpha", "version": "1.0.0", "actor": "alice", "timestamp": "2026-12-01T10:00:00Z"},
    {"event": "publish", "plugin_id": "p-beta", "version": "1.0.0", "actor": "alice", "timestamp": "2026-12-01T10:05:00Z"},
    {"event": "transfer", "plugin_id": "p-alpha", "actor": "alice", "new_owner": "bob", "timestamp": "2026-12-02T10:00:00Z"},
    {"event": "publish", "plugin_id": "p-alpha", "version": "1.0.1", "actor": "bob", "timestamp": "2026-12-02T14:00:00Z"},
    {"event": "transfer", "plugin_id": "p-alpha", "actor": "bob", "new_owner": "carol", "timestamp": "2026-12-05T10:00:00Z"},
    {"event": "yank", "plugin_id": "p-alpha", "version": "1.0.0", "actor": "carol", "timestamp": "2026-12-06T10:00:00Z"},
    {"event": "yank", "plugin_id": "p-alpha", "version": "1.0.1", "actor": "carol", "timestamp": "2026-12-06T10:10:00Z"},
    {"event": "yank", "plugin_id": "p-beta", "version": "1.0.0", "actor": "carol", "timestamp": "2026-12-06T10:20:00Z"},
]


def _build_ledger():
    res = handle_tool("append_ledger_events", {"events": SAMPLE_EVENTS})
    assert res["ok"] is True
    return res["result"]["ledger"]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-registry-audit-log"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_append_and_verify_chain() -> None:
    ledger = _build_ledger()
    assert len(ledger) == 8
    first_half = handle_tool("append_ledger_events", {"events": SAMPLE_EVENTS[:3]})["result"]["ledger"]
    extended = handle_tool("append_ledger_events", {"ledger": first_half, "events": SAMPLE_EVENTS[3:]})
    assert extended["ok"] is True
    assert extended["result"]["head_hash"] == ledger[-1]["hash"]
    verified = handle_tool("verify_hash_chain", {"ledger": extended["result"]["ledger"]})
    assert verified["ok"] is True
    assert verified["result"]["valid"] is True


def test_verify_detects_tampering() -> None:
    ledger = _build_ledger()
    tampered = [dict(e) for e in ledger]
    tampered[2]["new_owner"] = "mallory"
    verified = handle_tool("verify_hash_chain", {"ledger": tampered})
    assert verified["ok"] is True
    assert verified["result"]["valid"] is False
    assert any(i["seq"] == 3 and i["issue"] == "hash_mismatch" for i in verified["result"]["issues"])


def test_verify_detects_timestamp_regression() -> None:
    events = [
        {"event": "publish", "plugin_id": "a", "version": "1.0.0", "actor": "alice", "timestamp": "2026-12-05T10:00:00Z"},
        {"event": "publish", "plugin_id": "a", "version": "1.0.1", "actor": "alice", "timestamp": "2026-12-04T10:00:00Z"},
    ]
    ledger = handle_tool("append_ledger_events", {"events": events})["result"]["ledger"]
    verified = handle_tool("verify_hash_chain", {"ledger": ledger})
    assert verified["result"]["valid"] is False
    assert verified["result"]["issues"][0]["issue"] == "timestamp_regression"


def test_detect_suspicious_activity() -> None:
    ledger = _build_ledger()
    res = handle_tool(
        "detect_suspicious_activity",
        {"ledger": ledger, "yank_burst_threshold": 3, "yank_window_minutes": 60, "transfer_jump_days": 14},
    )
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["mass_yank_alerts"] == 1
    assert summary["ownership_jump_alerts"] == 1
    assert summary["post_transfer_publish_alerts"] == 1


def test_replay_ledger_state_point_in_time() -> None:
    ledger = _build_ledger()
    mid = handle_tool("replay_ledger_state", {"ledger": ledger, "max_seq": 4})
    assert mid["ok"] is True
    assert mid["result"]["plugins"]["p-alpha"]["owner"] == "bob"
    assert mid["result"]["plugins"]["p-alpha"]["active_versions"] == ["1.0.0", "1.0.1"]
    end = handle_tool("replay_ledger_state", {"ledger": ledger, "as_of": "2026-12-07T00:00:00Z"})
    assert end["result"]["plugins"]["p-alpha"]["owner"] == "carol"
    assert end["result"]["plugins"]["p-alpha"]["active_versions"] == []
    assert set(end["result"]["plugins"]["p-alpha"]["yanked_versions"]) == {"1.0.0", "1.0.1"}


def test_render_audit_summary() -> None:
    ledger = _build_ledger()
    res = handle_tool("render_audit_summary", {"ledger": ledger, "title": "Wave 17 Ledger Check"})
    assert res["ok"] is True
    assert res["result"]["valid"] is True
    assert res["result"]["alert_count"] == 3
    assert "# Wave 17 Ledger Check" in res["result"]["markdown"]


def test_errors_and_cli(capsys) -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("append_ledger_events", {"events": [{"event": "drop", "plugin_id": "x", "actor": "a", "timestamp": "2026-12-01T00:00:00Z"}]})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "verify_hash_chain", "--args", "{broken"]) == 2
    assert main(["--tool", "verify_hash_chain", "--args", json.dumps({"ledger": []})]) == 0
