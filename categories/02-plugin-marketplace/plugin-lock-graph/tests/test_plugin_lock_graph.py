"""Tests for plugin-lock-graph plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_lock_graph as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-lock-graph"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_resolve_install_order_waves() -> None:
    graph = {"app": ["auth", "cache"], "auth": ["core"], "cache": ["core"], "core": []}
    res = mod.resolve_install_order(graph)
    assert res["has_cycle"] is False
    assert res["waves"] == [["core"], ["auth", "cache"], ["app"]]
    assert res["install_order"] == ["core", "auth", "cache", "app"]


def test_resolve_install_order_detects_cycle() -> None:
    graph = {"a": ["b"], "b": ["c"], "c": ["a"]}
    res = mod.resolve_install_order(graph)
    assert res["has_cycle"] is True
    assert res["install_order"] == []
    assert len(res["cycle_path"]) >= 3


def test_detect_conflicts_diamond_and_mismatch() -> None:
    plugins = [
        {"id": "core", "version": "2.0.0", "dependencies": {}},
        {"id": "auth", "version": "1.0.0", "dependencies": {"core": "^1.0.0"}},
        {"id": "cache", "version": "1.0.0", "dependencies": {"core": ">=2.0.0", "missing-lib": "^0.1.0"}},
    ]
    res = mod.detect_conflicts(plugins)
    assert res["has_conflicts"] is True
    assert len(res["missing"]) == 1
    assert res["missing"][0]["dependency"] == "missing-lib"
    assert len(res["version_conflicts"]) == 1
    assert res["version_conflicts"][0]["requested_by"] == "auth"
    assert len(res["diamond_dependencies"]) == 1
    assert res["diamond_dependencies"][0]["dependency"] == "core"


def test_build_and_verify_lockfile_integrity() -> None:
    plugins = [
        {"id": "core", "version": "1.0.0", "dependencies": {}},
        {"id": "app", "version": "1.2.0", "dependencies": {"core": "^1.0.0"}},
    ]
    artifacts = {"core": "core-bundle-v1", "app": "app-bundle-v1.2"}
    lock = mod.build_lockfile(plugins, artifacts=artifacts)
    assert lock["package_count"] == 2
    assert lock["install_order"] == ["core", "app"]
    assert lock["packages"]["core"]["hash_source"] == "artifact"

    ok = mod.verify_lockfile(lock, artifacts)
    assert ok["valid"] is True
    assert ok["verified_count"] == 2

    tampered = mod.verify_lockfile(lock, {"core": "modified-payload", "extra": "x"})
    assert tampered["valid"] is False
    assert len(tampered["tampered"]) == 1
    assert tampered["missing"] == ["app"]
    assert tampered["unexpected"] == ["extra"]


def test_diff_lockfiles_blast_radius() -> None:
    old = mod.build_lockfile([
        {"id": "core", "version": "1.0.0", "dependencies": {}},
        {"id": "mid", "version": "1.0.0", "dependencies": {"core": "^1.0.0"}},
        {"id": "top", "version": "1.0.0", "dependencies": {"mid": "^1.0.0"}},
    ])
    new = mod.build_lockfile([
        {"id": "core", "version": "2.0.0", "dependencies": {}},
        {"id": "mid", "version": "1.0.0", "dependencies": {"core": "^2.0.0"}},
        {"id": "top", "version": "1.0.0", "dependencies": {"mid": "^1.0.0"}},
        {"id": "helper", "version": "0.1.0", "dependencies": {}},
    ])
    diff = mod.diff_lockfiles(old, new)
    assert diff["added"] == ["helper"]
    assert diff["major_bumps"] == ["core"]
    assert diff["upgraded"] == [{"plugin": "core", "from": "1.0.0", "to": "2.0.0"}]
    assert any(h["plugin"] == "mid" for h in diff["hash_changed"])
    assert diff["impacted_dependents"] == ["top"]


def test_build_lockfile_deterministic_manifest_hash() -> None:
    p1 = [{"id": "b", "version": "1.0.0", "dependencies": {}}, {"id": "a", "version": "1.0.0", "dependencies": {}}]
    p2 = list(reversed(p1))
    assert mod.build_lockfile(p1)["root_integrity"] == mod.build_lockfile(p2)["root_integrity"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("resolve_install_order", {"graph": {"a": []}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "resolve_install_order"

    assert mod.handle_tool("build_lockfile", {"plugins": [{"id": "a", "version": "bad"}]})["ok"] is False
    assert mod.handle_tool("verify_lockfile", {"lockfile": {}, "artifacts": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "resolve_install_order", "--args", json.dumps({"graph": {"app": ["lib"], "lib": []}})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["install_order"] == ["lib", "app"]

    assert mod.main(["--tool", "resolve_install_order", "--args", "{bad"]) == 2
