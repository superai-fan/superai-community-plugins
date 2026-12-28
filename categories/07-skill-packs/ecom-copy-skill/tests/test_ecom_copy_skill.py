"""Tests for superai-ecom-copy-skill."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import ecom_copy_skill as mod  # noqa: E402


def test_generate_copy_frameworks_bilingual() -> None:
    res_aida = mod.handle_tool(
        "generate_copy",
        {
            "product_name": "AirClean Mini",
            "framework": "AIDA",
            "language": "en",
            "audience": "light sleepers",
            "features": ["HEPA H13 filter", "22dB sleep mode"],
            "pain_points": ["dusty bedroom air"],
            "benefits": ["breathe cleaner air overnight"],
        },
    )
    assert res_aida["ok"] is True
    assert len(res_aida["result"]["sections"]) == 4
    assert "AirClean Mini" in res_aida["result"]["markdown"]

    res_pas = mod.handle_tool(
        "generate_copy",
        {"product_name": "静音加湿器", "framework": "PAS", "language": "zh"},
    )
    assert res_pas["ok"] is True
    assert [s["stage"] for s in res_pas["result"]["sections"]] == [
        "Problem (痛点)",
        "Agitation (放大)",
        "Solution (方案)",
    ]

    res_fab = mod.generate_copy("DeskLamp Pro", "FAB", features=["CRI 95 LED"])
    assert len(res_fab["sections"]) == 3
    assert "CRI 95 LED" in res_fab["sections"][0]["text"]


def test_score_title_seo_high_and_low() -> None:
    strong = mod.score_title_seo(
        "Portable 35W Quiet HEPA Air Purifier for Bedroom and Office",
        keywords=["air purifier", "HEPA", "bedroom"],
    )
    assert strong["score"] >= 85
    assert strong["tier"] == "A"
    assert strong["missing_keywords"] == []

    weak = mod.score_title_seo(
        "Cup cup cup!!!",
        keywords=["insulated", "stainless"],
    )
    assert weak["score"] < 50
    assert weak["tier"] == "D"
    assert weak["missing_keywords"] == ["insulated", "stainless"]
    assert len(weak["tips"]) >= 3


def test_lint_forbidden_words_zh_en_and_custom() -> None:
    zh_res = mod.lint_forbidden_words(
        "全网第一净化器，100%有效并能根治过敏，仅限今天。",
        extra_forbidden=["内部专供"],
    )
    assert zh_res["status"] == "FAIL"
    assert zh_res["severity_counts"]["high"] >= 2
    assert zh_res["severity_counts"]["medium"] >= 1
    assert zh_res["severity_counts"]["low"] >= 1

    en_res = mod.lint_forbidden_words(
        "The #1 cure for insomnia with guaranteed results! 内部专供",
        extra_forbidden=["内部专供"],
    )
    assert en_res["status"] == "FAIL"
    categories = {i["category"] for i in en_res["issues"]}
    assert "absolute_superlative" in categories
    assert "medical_claim" in categories
    assert "custom_forbidden" in categories


def test_lint_forbidden_words_clean_pass() -> None:
    clean = mod.lint_forbidden_words("35W air purifier designed for rooms up to 25 square meters.")
    assert clean["status"] == "PASS"
    assert clean["issue_count"] == 0


def test_handle_tool_errors_and_validation() -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("generate_copy", {"framework": "AIDA"})["ok"] is False
    assert mod.handle_tool("generate_copy", {"product_name": "X", "framework": "BAD"})["ok"] is False
    assert mod.handle_tool("score_title_seo", {"title": "   "})["ok"] is False
    assert mod.handle_tool("lint_forbidden_words", {"text": ""})["ok"] is False
    assert mod.handle_tool("score_title_seo", "not-a-dict")["ok"] is False  # type: ignore[arg-type]


def test_cli_main_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-ecom-copy-skill"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "score_title_seo",
        "--args",
        json.dumps({"title": "便携 500ml 保温杯 办公室家用", "keywords": ["保温杯"]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["matched_keywords"] == ["保温杯"]

    assert mod.main(["--tool", "lint_forbidden_words", "--args", "{bad json"]) == 1
    capsys.readouterr()


def test_manifest_and_skill_md_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ecom-copy-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert set(manifest["compat"]) == {"superai", "mcp", "skill_md", "dsh"}
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True

    skill_text = (PLUGIN_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill_text.startswith("---\n")
    assert "name: ecom-copy-skill" in skill_text
    assert "description:" in skill_text
