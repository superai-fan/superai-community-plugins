"""Tests for storage-arch-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-storage-arch-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: storage-arch-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_lifecycle_tiering() -> None:
    good = handle_tool("audit_lifecycle_tiering", {"has_warm_transition": True, "has_archive_transition": True, "has_expiry_policy": True, "abort_incomplete_multipart": True, "noncurrent_version_expiry_days": 30})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    warn = handle_tool("audit_lifecycle_tiering", {})
    assert warn["ok"] is True and warn["result"]["status"] == "CONDITIONAL"


def test_audit_durability_security() -> None:
    good = handle_tool("audit_durability_security", {"public_access_blocked": True, "encrypted_at_rest": True, "versioning_enabled": True, "multi_az_durable": True, "cross_region_replication": True, "snapshots_automated": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_durability_security", {"public_access_blocked": False, "encrypted_at_rest": False, "multi_az_durable": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_prefix_skew() -> None:
    good = handle_tool("audit_prefix_skew", {"prefixes": [{"prefix": "a3f/events/", "peak_ops_per_sec": 800, "monotonic_key": False}]})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_prefix_skew", {"prefixes": [{"prefix": "2026/12/26/", "peak_ops_per_sec": 5000, "monotonic_key": True}], "max_ops_per_prefix": 3500})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_estimate_storage_egress_cost() -> None:
    res = handle_tool("estimate_storage_egress_cost", {"hot_tb": 10, "warm_tb": 20, "archive_tb": 50, "egress_gb": 1000, "hot_rate_tb": 20, "warm_rate_tb": 10, "archive_rate_tb": 4, "egress_rate_gb": 0.1})
    assert res["ok"] is True
    assert res["result"]["monthly_storage_cost"] == 600.0
    assert res["result"]["monthly_egress_cost"] == 100.0
    assert res["result"]["monthly_total_cost"] == 700.0


def test_render_storage_review() -> None:
    rep = handle_tool("render_storage_review", {
        "store_name": "media-lake",
        "lifecycle": {"has_warm_transition": True, "has_archive_transition": True, "has_expiry_policy": True, "abort_incomplete_multipart": True, "noncurrent_version_expiry_days": 30},
        "durability": {"public_access_blocked": True, "encrypted_at_rest": True, "versioning_enabled": True, "multi_az_durable": True, "cross_region_replication": True, "snapshots_automated": True},
        "prefixes": [{"prefix": "obj/", "peak_ops_per_sec": 300}],
        "cost": {"hot_tb": 5, "egress_gb": 200},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("estimate_storage_egress_cost", {"hot_tb": -1})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"hot_tb": 2, "egress_gb": 100})
    assert main(["--tool", "estimate_storage_egress_cost", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["monthly_total_cost"] > 0
    assert main(["--tool", "estimate_storage_egress_cost", "--args", "{bad"]) == 2
