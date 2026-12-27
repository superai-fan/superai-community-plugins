"""Tests for clarify-q-planner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import clarify_q_planner as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-clarify-q-planner"
    assert manifest["slug"] == "clarify-q-planner"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_score_request_ambiguity_vague_vs_clear() -> None:
    vague = mod.score_request_ambiguity("Make it faster and better soon.")
    clear = mod.score_request_ambiguity(
        "Update only the billing endpoint for finance by 2026-05-15 to return JSON under 250ms, "
        "without breaking v1 compatibility, and return empty list on missing records."
    )
    assert vague["ambiguity_score"] > 70
    assert vague["ready_to_execute"] is False
    assert clear["ambiguity_score"] <= 20
    assert clear["ready_to_execute"] is True
    assert len(clear["missing_dimensions"]) == 0


def test_detect_vague_terms_bilingual() -> None:
    en = mod.detect_vague_terms("Build a fast, clean, scalable tool soon.")
    assert {"fast", "clean", "scalable", "soon"}.issubset(set(en["terms"]))

    zh = mod.detect_vague_terms("尽快把界面优化得更好一些。")
    assert {"尽快", "优化", "更好", "一些"}.issubset(set(zh["terms"]))


def test_plan_clarifying_questions_ranked_en_and_zh() -> None:
    en = mod.plan_clarifying_questions("Optimize the dashboard soon.", top_k=3, language="en")
    assert en["question_count"] == 3
    assert en["questions"][0]["priority"] == "high"

    zh = mod.plan_clarifying_questions("尽快优化报表。", top_k=2, language="zh")
    assert zh["question_count"] == 2
    assert any("\u4e00" <= ch <= "\u9fff" for ch in zh["questions"][0]["question"])


def test_check_clarification_resolution_tracks_reduction() -> None:
    res = mod.check_clarification_resolution(
        "Improve search.",
        [
            "Only the docs service, target latency under 300ms.",
            "Deliver a Markdown report for engineering by 2026-05-20.",
            "Must not drop existing filters; return empty list on timeout.",
        ],
    )
    assert res["ambiguity_reduction"] >= 40
    assert "scope" in res["resolved_dimensions"]
    assert "metrics" in res["resolved_dimensions"]
    assert "deadline" in res["resolved_dimensions"]


def test_render_intake_checklist_markdown_and_json() -> None:
    md = mod.render_intake_checklist("Make exports faster soon.", top_k=3, fmt="markdown")
    assert "# Clarifying Question Checklist" in md["rendered"]
    assert "## Ranked Clarifying Questions" in md["rendered"]

    js = mod.render_intake_checklist("Make exports faster soon.", top_k=3, fmt="json")
    parsed = json.loads(js["rendered"])
    assert len(parsed["questions"]) == 3


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("score_request_ambiguity", {"request": "  "})["ok"] is False
    assert mod.handle_tool("plan_clarifying_questions", {"request": "hi", "top_k": 0})["ok"] is False
    assert mod.handle_tool("plan_clarifying_questions", {"request": "hi", "language": "de"})["ok"] is False
    assert mod.handle_tool("render_intake_checklist", {"request": "hi", "fmt": "yaml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "detect_vague_terms",
        "--args", json.dumps({"text": "Please make this faster ASAP."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "faster" in out["result"]["terms"]
