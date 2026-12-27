"""Tests for bundle-size-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import bundle_size_auditor as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

SAMPLE_FILES = {
    "superai-plugin.json": '{"id":"superai-demo"}',
    "LICENSE": "MIT License",
    "README.md": "# Demo\n" + ("hello world " * 20),
    "src/demo.py": "def add(a, b):\n    # comment\n    return a + b\n",
    "tests/test_demo.py": "def test_add():\n    assert add(1, 2) == 3\n",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-bundle-size-auditor"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_audit_bundle_sizes_and_budgets() -> None:
    ok = mod.audit_bundle_sizes(SAMPLE_FILES, max_total_bytes=10_000, max_file_bytes=5_000)
    assert ok["within_budget"] is True
    assert ok["total_code_loc"] == 2
    assert ok["savings_pct"] > 0

    over = mod.audit_bundle_sizes(SAMPLE_FILES, max_total_bytes=100, max_file_bytes=80)
    assert over["within_budget"] is False
    kinds = {v["kind"] for v in over["violations"]}
    assert "total_over_budget" in kinds
    assert "file_over_budget" in kinds


def test_estimate_compression_ratio() -> None:
    res = mod.estimate_compression_ratio({"big.txt": "repeat-" * 200})
    assert res["raw_bytes"] == 1400
    assert res["levels"]["level_9"]["compressed_bytes"] < res["raw_bytes"]
    assert res["levels"]["level_9"]["savings_pct"] > 80.0


def test_detect_duplicate_blobs() -> None:
    dup_content = "identical payload content\n" * 10
    res = mod.detect_duplicate_blobs({"a.txt": dup_content, "b.txt": dup_content, "c.txt": "unique"})
    assert res["has_duplicates"] is True
    assert res["duplicate_group_count"] == 1
    assert res["reclaimable_bytes"] == len(dup_content.encode("utf-8"))


def test_check_bundle_hygiene() -> None:
    assert mod.check_bundle_hygiene(SAMPLE_FILES)["healthy"] is True

    bad = mod.check_bundle_hygiene({"asset.bin": "raw", "data.txt": "x" * 100}, max_asset_bytes=50)
    assert bad["healthy"] is False
    kinds = {i["kind"] for i in bad["issues"]}
    assert "missing_license" in kinds
    assert "missing_manifest" in kinds
    assert "binary_extension" in kinds
    assert "bloated_asset" in kinds


def test_recommend_size_optimizations() -> None:
    fmap = dict(SAMPLE_FILES)
    fmap["copy_a.txt"] = "dup" * 50
    fmap["copy_b.txt"] = "dup" * 50
    res = mod.recommend_size_optimizations(fmap, max_total_bytes=500, max_file_bytes=120)
    assert res["action_count"] >= 2
    assert res["estimated_savings_bytes"] > 0


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("estimate_compression_ratio", {"files": {"a.py": "x = 1\n"}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "estimate_compression_ratio"

    assert mod.handle_tool("audit_bundle_sizes", {"files": ["not-a-dict"]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_duplicate_blobs", "--args", json.dumps({"files": {"x": "same", "y": "same"}})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["duplicate_group_count"] == 1

    assert mod.main(["--tool", "detect_duplicate_blobs", "--args", "{bad"]) == 2
