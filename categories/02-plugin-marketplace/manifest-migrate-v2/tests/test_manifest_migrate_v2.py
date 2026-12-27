"""Tests for manifest-migrate-v2 plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import manifest_migrate_v2 as mod


def _self_manifest() -> dict:
    return json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))


def test_manifest_metadata_and_self_validation() -> None:
    manifest = _self_manifest()
    assert mod.detect_manifest_dialect(manifest)["dialect"] == "superai_v2"
    assert mod.validate_v2_manifest(manifest)["valid"] is True
    assert manifest["id"] == mod.PLUGIN_ID == "superai-manifest-migrate-v2"
    assert manifest["category"] == "插件市场与管理"


def test_detect_manifest_dialects() -> None:
    assert mod.detect_manifest_dialect({"slug": "a", "summary": "x"})["dialect"] == "superai_v1"
    assert mod.detect_manifest_dialect({"tools": [], "serverInfo": {}})["dialect"] == "mcp_legacy"
    assert mod.detect_manifest_dialect({"name": "pkg", "keywords": ["a"]})["dialect"] == "npm_package"
    assert mod.detect_manifest_dialect({"foo": "bar"})["dialect"] == "custom"


def test_migrate_legacy_npm_to_v2() -> None:
    legacy = {
        "name": "My_Demo_Tool",
        "version": "0.5",
        "description": "Offline utility for formatting local config files.",
        "keywords": ["config", "format"],
        "license": "Apache-2.0",
        "mode": "stdio",
    }
    res = mod.migrate_manifest_to_v2(legacy)
    assert res["source_dialect"] == "npm_package"
    assert res["valid_v2"] is True
    assert res["requires_manual_review"] is True
    m = res["migrated"]
    assert m["id"] == "superai-my-demo-tool"
    assert m["slug"] == "my-demo-tool"
    assert m["version"] == "0.5.0"
    assert m["execution_mode"] == "local_bridge"
    assert m["license"] == "MIT"
    assert 6 <= len(m["intent_tags"]) <= 10


def test_validate_v2_manifest_flags_errors() -> None:
    bad = {"id": "bad", "slug": "Bad_Slug", "version": "x", "license": "BSD", "intent_tags": ["a"], "summary_en": "short", "summary_zh": "短"}
    res = mod.validate_v2_manifest(bad)
    assert res["valid"] is False
    assert res["error_count"] >= 5


def test_diff_manifest_migration() -> None:
    src = {"name": "demo", "version": "1.0"}
    dst = {"id": "superai-demo", "slug": "demo", "version": "1.0.0"}
    diff = mod.diff_manifest_migration(src, dst)
    assert "id" in diff["added_keys"]
    assert "name" in diff["dropped_keys"]
    assert diff["changed_keys"] == [{"key": "version", "from": "1.0", "to": "1.0.0"}]


def test_batch_migrate_with_isolation() -> None:
    res = mod.batch_migrate_manifests([{"name": "alpha", "description": "Valid alpha plugin description."}, "not-a-dict"])
    assert res["total"] == 2
    assert res["succeeded"] == 1
    assert res["failed"] == 1
    assert res["migrated"][0]["id"] == "superai-alpha"


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("validate_v2_manifest", {"manifest": _self_manifest()})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "validate_v2_manifest"

    assert mod.handle_tool("migrate_manifest_to_v2", {"manifest": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_manifest_dialect", "--args", json.dumps({"manifest": {"name": "x", "keywords": []}})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["dialect"] == "npm_package"

    assert mod.main(["--tool", "detect_manifest_dialect", "--args", "{bad"]) == 2
