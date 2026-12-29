"""Tests for streaming-arch-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-streaming-arch-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: streaming-arch-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_partition_and_groups() -> None:
    good = handle_tool("audit_partition_and_groups", {
        "partitions": 12,
        "max_consumers": 10,
        "replication_factor": 3,
        "min_insync_replicas": 2,
        "unclean_leader_election": False,
        "assignor": "cooperative_sticky",
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_partition_and_groups", {"partitions": 6, "replication_factor": 2, "min_insync_replicas": 1, "unclean_leader_election": True})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_retention_compaction() -> None:
    good = handle_tool("audit_retention_compaction", {"cleanup_policy": "compact_delete", "retention_days": 14, "tombstone_retention_hours": 48, "max_message_kb": 512, "compression_codec": "zstd"})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_retention_compaction", {"cleanup_policy": "delete", "retention_days": 0})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_registry_and_lag() -> None:
    good = handle_tool("audit_registry_and_lag", {"schema_registry_enabled": True, "compatibility_mode": "backward", "lag_alert_configured": True, "offset_retention_days": 14})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_registry_and_lag", {"schema_registry_enabled": False, "lag_alert_configured": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_compute_stream_capacity() -> None:
    res = handle_tool("compute_stream_capacity", {"events_per_sec": 1024, "avg_event_bytes": 1024, "replication_factor": 3, "retention_days": 7, "compression_ratio": 0.5})
    assert res["ok"] is True
    assert res["result"]["raw_ingest_mb_s"] == 1.0
    assert res["result"]["compressed_ingest_mb_s"] == 0.5
    assert res["result"]["replicated_write_mb_s"] == 1.5
    assert res["result"]["total_storage_tb"] > 0


def test_render_streaming_review() -> None:
    rep = handle_tool("render_streaming_review", {
        "topic_name": "orders.events",
        "partitions_cfg": {"partitions": 12, "replication_factor": 3, "min_insync_replicas": 2, "unclean_leader_election": False, "assignor": "cooperative_sticky"},
        "retention_cfg": {"cleanup_policy": "delete", "retention_days": 7, "compression_codec": "lz4"},
        "registry_cfg": {"schema_registry_enabled": True, "compatibility_mode": "full", "lag_alert_configured": True},
        "capacity_cfg": {"events_per_sec": 500, "avg_event_bytes": 512, "replication_factor": 3, "retention_days": 7},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_retention_compaction", {"cleanup_policy": "bogus"})["ok"] is False
    assert handle_tool("compute_stream_capacity", {"events_per_sec": 0, "avg_event_bytes": 100, "replication_factor": 3, "retention_days": 7})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"events_per_sec": 100, "avg_event_bytes": 512, "replication_factor": 3, "retention_days": 7})
    assert main(["--tool", "compute_stream_capacity", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_storage_tb"] > 0
    assert main(["--tool", "compute_stream_capacity", "--args", "{bad"]) == 2
