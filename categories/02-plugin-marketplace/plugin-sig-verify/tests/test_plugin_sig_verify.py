"""Tests for plugin-sig-verify plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_sig_verify as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

FILES = {
    "README.md": "# Demo\n",
    "src/app.py": "def main():\n    return 0\n",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-sig-verify"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_build_and_verify_tree_manifest() -> None:
    m1 = mod.build_tree_manifest(FILES, plugin_id="superai-demo")
    m2 = mod.build_tree_manifest({"./src\\app.py": FILES["src/app.py"], "README.md": FILES["README.md"]}, plugin_id="superai-demo")
    assert m1["root_digest"] == m2["root_digest"]
    assert mod.verify_tree_manifest(m1, FILES)["valid"] is True

    tampered = mod.verify_tree_manifest(m1, {"README.md": "# Hacked\n", "extra.txt": "bad"})
    assert tampered["valid"] is False
    assert len(tampered["modified"]) == 1
    assert tampered["missing"] == ["src/app.py"]
    assert tampered["extra"] == ["extra.txt"]


def test_diff_tree_manifests() -> None:
    old = mod.build_tree_manifest(FILES)
    new = mod.build_tree_manifest({"README.md": "# Demo v2\n", "src/util.py": "x = 1\n"})
    diff = mod.diff_tree_manifests(old, new)
    assert diff["has_changes"] is True
    assert diff["added"] == ["src/util.py"]
    assert diff["removed"] == ["src/app.py"]
    assert diff["modified"] == ["README.md"]


def test_issue_and_verify_release_receipt() -> None:
    manifest = mod.build_tree_manifest(FILES, plugin_id="superai-demo")
    issued = mod.issue_release_receipt("superai-demo", "1.0.0", manifest, released_at="2026-12-26")
    receipt = issued["receipt"]
    assert receipt["seal"].startswith("sha256-")
    assert "# Release Receipt: superai-demo 1.0.0" in issued["markdown"]
    assert mod.verify_release_receipt(receipt, manifest)["valid"] is True

    bad_rec = dict(receipt, version="9.9.9")
    bad = mod.verify_release_receipt(bad_rec, manifest)
    assert bad["valid"] is False
    assert bad["seal_valid"] is False


def test_unsafe_path_rejected() -> None:
    assert mod.handle_tool("build_tree_manifest", {"files": {"../escape.py": "x"}})["ok"] is False
    assert mod.handle_tool("build_tree_manifest", {"files": {"/abs/path.py": "x"}})["ok"] is False


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("build_tree_manifest", {"files": FILES})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "build_tree_manifest"
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_tree_manifest", "--args", json.dumps({"files": FILES})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["file_count"] == 2

    assert mod.main(["--tool", "build_tree_manifest", "--args", "{bad"]) == 2


def test_diff_tree_manifests_identical() -> None:
    m = mod.build_tree_manifest(FILES)
    diff = mod.diff_tree_manifests(m, m)
    assert diff["has_changes"] is False
    assert diff["byte_delta"] == 0
