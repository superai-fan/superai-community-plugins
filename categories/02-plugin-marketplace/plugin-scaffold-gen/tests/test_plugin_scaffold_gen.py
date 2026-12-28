"""Tests for superai-plugin-scaffold-gen."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_scaffold_gen as mod  # noqa: E402


def _sample_kwargs(mode: str = "cloud_mcp") -> dict:
    return {
        "slug": "sample-helper",
        "name_en": "Sample Helper",
        "name_zh": "示例助手",
        "category": "插件市场与管理",
        "execution_mode": mode,
        "summary_en": "Clean-room sample helper plugin for testing scaffolds.",
        "summary_zh": "用于测试脚手架生成的净室示例插件。",
        "intent_tags": ["sample", "helper", "示例"],
        "tool_name": "echo_text",
    }


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-scaffold-gen"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_validate_slug() -> None:
    ok = mod.validate_slug("demo-tool-1")
    assert ok["valid"] is True
    assert ok["plugin_id"] == "superai-demo-tool-1"
    assert ok["module_name"] == "demo_tool_1"
    assert ok["homepage"] == "https://superai.fan/plugins/demo-tool-1"

    bad = mod.validate_slug("Bad--Slug-")
    assert bad["valid"] is False
    assert len(bad["errors"]) >= 2


def test_plan_scaffold_standard_and_skill_md() -> None:
    plan = mod.plan_scaffold(**_sample_kwargs("cloud_mcp"))
    assert plan["file_list"] == [
        "LICENSE",
        "README.md",
        "src/__init__.py",
        "src/sample_helper.py",
        "superai-plugin.json",
        "tests/test_sample_helper.py",
    ]
    manifest = json.loads(plan["files"]["superai-plugin.json"])
    assert len(manifest) == 14
    assert manifest["homepage"] == "https://superai.fan/plugins/sample-helper"

    skill_plan = mod.plan_scaffold(**_sample_kwargs("skill_md"))
    assert "SKILL.md" in skill_plan["file_list"]


def test_write_scaffold_and_no_overwrite(tmp_path: Path) -> None:
    first = mod.write_scaffold(str(tmp_path), **_sample_kwargs())
    assert len(first["written"]) == 6
    assert first["skipped"] == []

    target = tmp_path / "sample-helper"
    (target / "README.md").write_text("custom", encoding="utf-8")

    second = mod.write_scaffold(str(tmp_path), overwrite=False, **_sample_kwargs())
    assert second["written"] == []
    assert len(second["skipped"]) == 6
    assert (target / "README.md").read_text(encoding="utf-8") == "custom"

    third = mod.write_scaffold(str(tmp_path), overwrite=True, **_sample_kwargs())
    assert len(third["written"]) == 6
    assert "Sample Helper" in (target / "README.md").read_text(encoding="utf-8")


def test_plan_scaffold_rejects_bad_inputs() -> None:
    bad_cat = _sample_kwargs()
    bad_cat["category"] = "Invalid"
    assert mod.handle_tool("plan_scaffold", bad_cat)["ok"] is False

    bad_tool = _sample_kwargs()
    bad_tool["tool_name"] = "Invalid-Name"
    assert mod.handle_tool("plan_scaffold", bad_tool)["ok"] is False

    bad_tags = _sample_kwargs()
    bad_tags["intent_tags"] = ["dup", "dup"]
    assert mod.handle_tool("plan_scaffold", bad_tags)["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-plugin-scaffold-gen"
    assert len(listed["tools"]) == 3

    rc = mod.main(["--tool", "validate_slug", "--args", json.dumps({"slug": "clean-plugin"})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["valid"] is True
