"""Tests for tool-compat-matrix plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tool_compat_matrix as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tool-compat-matrix"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_validate_compat_declaration_valid_and_invalid() -> None:
    ok = mod.validate_compat_declaration({
        "id": "superai-demo",
        "execution_mode": "local_bridge",
        "compat": ["superai", "mcp", "dsh"],
    })
    assert ok["valid"] is True
    assert ok["errors"] == []

    bad = mod.validate_compat_declaration({
        "id": "superai-skill-bad",
        "execution_mode": "local_bridge",
        "compat": ["skill_md", "bogus"],
    }, capabilities=["native_binary"])
    assert bad["valid"] is False
    assert len(bad["errors"]) >= 3


def test_evaluate_compat_matrix_multi_plugin() -> None:
    manifests = [
        {"id": "p1", "execution_mode": "local_bridge", "compat": ["superai", "mcp", "dsh"]},
        {"id": "p2", "execution_mode": "skill_md", "compat": ["superai", "mcp", "dsh", "skill_md"]},
    ]
    res = mod.evaluate_compat_matrix(manifests)
    assert res["total_plugins"] == 2
    assert res["summary"]["superai"]["supported"] == 2
    assert res["summary"]["skill_md"]["supported"] == 1
    assert res["summary"]["skill_md"]["unsupported"] == 1


def test_detect_mode_mismatches() -> None:
    res = mod.detect_mode_mismatches(
        {"id": "net-local", "execution_mode": "local_bridge", "compat": ["skill_md", "mcp"]},
        capabilities=["outbound_http"],
        artifacts=["README.md"],
    )
    assert res["compatible"] is False
    kinds = {m["kind"] for m in res["mismatches"]}
    assert "isolation_violation" in kinds
    assert "missing_artifact" in kinds


def test_generate_migration_checklist() -> None:
    res = mod.generate_migration_checklist(
        {"id": "superai-plain", "execution_mode": "local_bridge", "compat": ["superai"]},
        target_host="skill_md",
    )
    assert res["target_mode"] in ("skill_md", "hybrid")
    assert any(s["id"] == "update_compat" for s in res["steps"])
    assert any(s["id"] == "skill_frontmatter" for s in res["steps"])


def test_check_python_runtime_matrix() -> None:
    res = mod.check_python_runtime_matrix(
        python_requires=">=3.10,<3.14",
        stdlib_features=["tomllib", "itertools_batched"],
        candidates=["3.9", "3.10", "3.11", "3.12", "3.13"],
    )
    assert res["minimum_feature_version"] == "3.12"
    assert res["compatible_versions"] == ["3.12", "3.13"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("check_python_runtime_matrix", {"python_requires": ">=3.11"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "check_python_runtime_matrix"

    assert mod.handle_tool("generate_migration_checklist", {"manifest": {}, "target_host": "invalid"})["ok"] is False
    assert mod.handle_tool("check_python_runtime_matrix", {"python_requires": "~=3.12"})["ok"] is False
    assert mod.handle_tool("nope", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_python_runtime_matrix", "--args", json.dumps({"python_requires": ">=3.12", "candidates": ["3.11", "3.12"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["compatible_versions"] == ["3.12"]

    assert mod.main(["--tool", "check_python_runtime_matrix", "--args", "{bad"]) == 2
