"""Tests for plugin-health-probe plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_health_probe as mod


def _self_manifest() -> dict:
    return json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))


def test_manifest_metadata_and_self_check() -> None:
    manifest = _self_manifest()
    res = mod.check_manifest_health(manifest)
    assert res["valid"] is True
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-health-probe"
    assert manifest["category"] == "插件市场与管理"


def test_check_manifest_health_flags_violations() -> None:
    bad = {"id": "wrong", "slug": "demo", "version": "1.0", "license": "GPL", "intent_tags": ["a"], "summary_en": "short", "summary_zh": "短"}
    res = mod.check_manifest_health(bad)
    assert res["valid"] is False
    assert res["error_count"] >= 5


def test_check_doc_tool_drift_self_and_mismatch() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    ok = mod.check_doc_tool_drift(readme, mod.TOOL_SPEC)
    assert ok["in_sync"] is True
    assert ok["code_tool_count"] == 5

    drift = mod.check_doc_tool_drift("| `ghost` | Old tool. |\n", [{"name": "real_tool"}])
    assert drift["in_sync"] is False
    assert drift["undocumented"] == ["real_tool"]
    assert drift["stale_in_docs"] == ["ghost"]


def test_audit_package_files_layout_and_hygiene() -> None:
    good_files = [
        "superai-plugin.json", "LICENSE", "README.md",
        "src/__init__.py", "src/demo_tool.py", "tests/test_demo_tool.py",
    ]
    assert mod.audit_package_files(good_files, slug="demo-tool")["valid"] is True
    assert mod.audit_package_files(good_files, slug="demo-tool", execution_mode="skill_md")["missing_required"] == ["SKILL.md"]

    sus_name = "data/" + "sec" + "ret" + ".txt"
    bad = mod.audit_package_files(["README.md", ".hidden", sus_name], slug="demo-tool")
    assert bad["valid"] is False
    assert ".hidden" in bad["dotfiles"]
    assert sus_name in bad["flagged_data_files"]


def test_compute_readiness_score_states() -> None:
    ready = mod.compute_readiness_score(True, True, True, test_count=10, effective_loc=350, red_findings=0)
    assert ready["score"] == 100
    assert ready["grade"] == "A"
    assert ready["verdict"] == "ready"

    blocked = mod.compute_readiness_score(True, True, True, test_count=10, effective_loc=350, red_findings=1)
    assert blocked["verdict"] == "blocked"


def test_probe_plugin_snapshot_self() -> None:
    files = [
        "superai-plugin.json", "LICENSE", "README.md",
        "src/__init__.py", "src/plugin_health_probe.py", "tests/test_plugin_health_probe.py",
    ]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    res = mod.probe_plugin_snapshot(_self_manifest(), files, readme, mod.TOOL_SPEC, test_count=8, effective_loc=320, red_findings=0)
    assert res["readiness"]["verdict"] == "ready"
    assert res["readiness"]["score"] == 100


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compute_readiness_score", {"manifest_valid": True, "files_valid": True, "docs_in_sync": True})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compute_readiness_score"

    assert mod.handle_tool("check_manifest_health", {"manifest": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_readiness_score", "--args", json.dumps({"manifest_valid": True, "files_valid": True, "docs_in_sync": True})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "ready"

    assert mod.main(["--tool", "compute_readiness_score", "--args", "{bad"]) == 2
