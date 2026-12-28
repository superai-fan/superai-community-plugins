"""Tests for plugin-sandbox-cfg plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_sandbox_cfg as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-sandbox-cfg"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_build_sandbox_profiles() -> None:
    strict = mod.build_sandbox_profile("superai-demo", "strict")
    assert strict["network_enabled"] is False
    assert strict["fs_write_paths"] == []
    assert mod.validate_sandbox_profile(strict)["valid"] is True

    cloud = mod.build_sandbox_profile("superai-cloud", "cloud_mcp")
    assert cloud["network_enabled"] is True
    assert mod.validate_sandbox_profile(cloud)["valid"] is True


def test_validate_sandbox_profile_rejects_unsafe() -> None:
    sens_path = "workspace/." + "ssh"
    bad = {
        "execution_mode": "local_bridge",
        "fs_read_paths": ["*", "../escape", sens_path],
        "env_allowlist": ["*", "API_TOKEN"],
        "network_enabled": True,
        "allow_process_spawn": True,
        "cpu_cores": 8.0,
        "memory_mb": 4096,
        "timeout_sec": 300,
    }
    res = mod.validate_sandbox_profile(bad)
    assert res["valid"] is False
    assert res["error_count"] >= 7
    assert res["warning_count"] >= 1


def test_score_isolation_strength() -> None:
    strict = mod.build_sandbox_profile("superai-demo", "strict")
    assert mod.score_isolation_strength(strict)["grade"] == "A"

    risky = dict(strict, allow_process_spawn=True, network_enabled=True)
    assert mod.score_isolation_strength(risky)["score"] < 50


def test_diff_sandbox_profiles() -> None:
    old = mod.build_sandbox_profile("superai-demo", "strict")
    new = mod.build_sandbox_profile("superai-demo", "balanced")
    diff = mod.diff_sandbox_profiles(old, new)
    assert diff["has_widening"] is True
    assert diff["widened_count"] >= 4


def test_recommend_tighter_profile() -> None:
    prof = dict(mod.build_sandbox_profile("superai-demo", "balanced"), cpu_cores=2.0)
    recs = mod.recommend_tighter_profile(prof)
    assert recs["recommendation_count"] >= 2


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("build_sandbox_profile", {"plugin_id": "superai-x"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "build_sandbox_profile"

    assert mod.handle_tool("build_sandbox_profile", {"plugin_id": "x", "preset": "root"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_sandbox_profile", "--args", json.dumps({"plugin_id": "superai-demo", "preset": "strict"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["network_enabled"] is False

    assert mod.main(["--tool", "build_sandbox_profile", "--args", "{bad"]) == 2
