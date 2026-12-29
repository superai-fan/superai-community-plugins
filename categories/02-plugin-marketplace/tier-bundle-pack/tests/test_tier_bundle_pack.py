"""Tests for tier-bundle-pack plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tier_bundle_pack as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

CATALOG = [
    {"id": "superai-sec-a", "category": "安全与权限", "execution_mode": "local_bridge", "intent_tags": ["security", "audit", "rbac"]},
    {"id": "superai-sec-b", "category": "安全与权限", "execution_mode": "local_bridge", "intent_tags": ["security", "audit", "spdx"], "dependencies": ["superai-core"]},
    {"id": "superai-dev-a", "category": "开发与运行时", "execution_mode": "cloud_mcp", "intent_tags": ["ast", "lint", "test"]},
    {"id": "superai-svg-a", "category": "视觉与多模态", "execution_mode": "cloud_mcp", "intent_tags": ["svg", "chart", "diagram"]},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tier-bundle-pack"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_build_role_bundle() -> None:
    sec = mod.build_role_bundle("sec", CATALOG, max_size=2)
    assert sec["selected_count"] == 2
    assert set(sec["selected_ids"]) == {"superai-sec-a", "superai-sec-b"}

    creator = mod.build_role_bundle("creator", CATALOG)
    assert creator["selected_ids"][0] == "superai-svg-a"


def test_audit_bundle_composition() -> None:
    res = mod.audit_bundle_composition(CATALOG[:2], overlap_threshold=0.5)
    assert res["healthy"] is False
    assert len(res["missing_dependencies"]) == 1
    assert res["missing_dependencies"][0]["missing_dependency"] == "superai-core"
    assert len(res["high_overlaps"]) == 1


def test_balance_execution_modes() -> None:
    skewed = mod.balance_execution_modes([
        {"id": "a", "execution_mode": "local_bridge"},
        {"id": "b", "execution_mode": "local_bridge"},
        {"id": "c", "execution_mode": "local_bridge"},
    ])
    assert skewed["balanced"] is False
    assert skewed["skewed_modes"] == ["local_bridge"]

    bal = mod.balance_execution_modes(CATALOG)
    assert bal["balanced"] is True


def test_emit_install_manifest_order_and_hash() -> None:
    bundle = [
        {"id": "app", "version": "2.0.0", "dependencies": ["core"]},
        {"id": "core", "version": "1.0.0", "dependencies": []},
    ]
    m1 = mod.emit_install_manifest("starter-dev", bundle)
    m2 = mod.emit_install_manifest("starter-dev", list(reversed(bundle)))
    assert m1["install_order"] == ["core", "app"]
    assert m1["manifest_sha256"] == m2["manifest_sha256"]


def test_compare_starter_packs() -> None:
    diff = mod.compare_starter_packs(CATALOG[:2], CATALOG[1:3])
    assert diff["shared_plugins"] == ["superai-sec-b"]
    assert diff["only_in_a"] == ["superai-sec-a"]
    assert diff["only_in_b"] == ["superai-dev-a"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("balance_execution_modes", {"bundle": CATALOG})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "balance_execution_modes"

    assert mod.handle_tool("build_role_bundle", {"role": "wizard", "catalog": CATALOG})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_role_bundle", "--args", json.dumps({"role": "creator", "catalog": CATALOG})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["selected_ids"][0] == "superai-svg-a"

    assert mod.main(["--tool", "build_role_bundle", "--args", "{bad"]) == 2
