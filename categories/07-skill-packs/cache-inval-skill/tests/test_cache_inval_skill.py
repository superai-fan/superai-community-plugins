"""Tests for cache-inval-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-cache-inval-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: cache-inval-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_cache_pattern() -> None:
    good = handle_tool("audit_cache_pattern", {"pattern": "cache_aside", "deletes_on_write": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_cache_pattern", {"pattern": "write_behind", "loss_tolerant": False, "durable_write_queue": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_herd_and_negative() -> None:
    good = handle_tool("audit_herd_and_negative", {"singleflight_or_lock": True, "lock_lease_sec": 10, "negative_caching": True, "negative_ttl_sec": 60})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_herd_and_negative", {"singleflight_or_lock": False, "negative_caching": False, "bloom_filter": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_audit_key_versioning_ttl() -> None:
    good = handle_tool("audit_key_versioning_ttl", {
        "keys": [{"pattern": "app:v2:tenant:profile", "ttl_sec": 300, "jitter_pct": 15, "tenant_scoped": True, "has_version_tag": True}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_key_versioning_ttl", {
        "keys": [{"pattern": "profile", "ttl_sec": 0, "jitter_pct": 0, "tenant_scoped": False, "has_version_tag": False}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_compute_cache_sizing() -> None:
    res = handle_tool("compute_cache_sizing", {"entry_count": 1024, "avg_key_bytes": 64, "avg_value_bytes": 864, "metadata_overhead_bytes": 96, "headroom_factor": 1.5})
    assert res["ok"] is True
    assert res["result"]["bytes_per_entry"] == 1024
    assert res["result"]["raw_memory_mb"] == 1.0
    assert res["result"]["recommended_memory_mb"] == 1.5


def test_render_cache_review() -> None:
    rep = handle_tool("render_cache_review", {
        "service_name": "profile-cache",
        "pattern_cfg": {"pattern": "cache_aside", "deletes_on_write": True},
        "herd_cfg": {"singleflight_or_lock": True, "lock_lease_sec": 5, "negative_caching": True, "negative_ttl_sec": 60},
        "keys": [{"pattern": "prof:v1:t", "ttl_sec": 120, "jitter_pct": 10, "tenant_scoped": True, "has_version_tag": True}],
        "sizing": {"entry_count": 10000, "avg_value_bytes": 512},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_cache_pattern", {"pattern": "invalid"})["ok"] is False
    assert handle_tool("compute_cache_sizing", {"entry_count": 0, "avg_value_bytes": 10})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "compute_cache_sizing", "--args", json.dumps({"entry_count": 1000, "avg_value_bytes": 256})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["recommended_memory_mb"] > 0
    assert main(["--tool", "compute_cache_sizing", "--args", "{bad"]) == 2
