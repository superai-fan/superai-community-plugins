"""Tests for superai-creator-topic-skill."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import creator_topic_skill as mod  # noqa: E402


def test_generate_topic_matrix_en_and_zh() -> None:
    en = mod.generate_topic_matrix(
        niche="indie dev",
        pillars=["Distribution", "Pricing"],
        audience="solo builders",
        language="en",
    )
    assert en["topic_count"] == 12
    assert en["topics"][0]["pillar"] == "Distribution"

    zh = mod.generate_topic_matrix(
        niche="AI 效率",
        pillars=["知识库"],
        angles=["tutorial", "listicle"],
        language="zh",
    )
    assert zh["topic_count"] == 2
    assert "知识库" in zh["topics"][0]["title"]


def test_score_headline_strong_and_clickbait() -> None:
    strong = mod.score_headline("How 3 Checklist Steps Cut Weekly Planning Time by 50%")
    assert strong["score"] >= 85
    assert strong["tier"] == "A"

    weak = mod.score_headline("震惊！！！")
    assert weak["score"] < 50
    assert weak["breakdown"]["hygiene"] < 10


def test_build_content_calendar_rotation() -> None:
    cal = mod.build_content_calendar(
        topics=["Topic A", "Topic B", "Topic C"],
        platforms=["xiaohongshu", "zhihu"],
        days=7,
        start_day="Mon",
    )
    assert cal["entry_count"] == 7
    assert cal["calendar"][0]["day"] == "Mon"
    assert cal["calendar"][6]["day"] == "Sun"
    assert cal["calendar"][1]["platform"] == "zhihu"


def test_adapt_platform_format_constraints() -> None:
    x_post = mod.adapt_platform_format(
        title="Launch Checklist",
        body="A" * 350,
        platform="x",
        hashtags=["indie", "launch", "extra"],
    )
    assert x_post["truncated"] is True
    assert x_post["char_count"] <= 280
    assert len(x_post["hashtags_used"]) == 2

    xhs = mod.adapt_platform_format(
        title="3 个效率模板",
        body="先记录待办。每天只挑 3 件大事。每周五复盘。",
        platform="xiaohongshu",
        hashtags=["效率", "模板"],
    )
    assert xhs["truncated"] is False
    assert "【3 个效率模板】" in xhs["adapted_content"]
    assert "#效率" in xhs["adapted_content"]


def test_handle_tool_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_topic_matrix", {"niche": "AI", "pillars": []})["ok"] is False
    assert mod.handle_tool("score_headline", {"headline": ""})["ok"] is False
    assert mod.handle_tool("adapt_platform_format", {"title": "T", "body": "B", "platform": "unknown"})["ok"] is False
    assert mod.handle_tool("build_content_calendar", {"topics": ["A"], "days": 0})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-creator-topic-skill"
    assert len(listed["tools"]) == 4

    rc = mod.main([
        "--tool",
        "score_headline",
        "--args",
        json.dumps({"headline": "为什么这 5 个复盘模板能帮你省下 3 小时？"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["score"] >= 70


def test_manifest_and_skill_md_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-creator-topic-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert set(manifest["compat"]) == {"superai", "mcp", "skill_md", "dsh"}

    skill_text = (PLUGIN_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill_text.startswith("---\n")
    assert "name: creator-topic-skill" in skill_text
    assert "description:" in skill_text
