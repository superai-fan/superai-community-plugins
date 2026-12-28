"""Tests for superai-prd-comment-miner."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest = json.loads((Path(__file__).resolve().parent.parent / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-prd-comment-miner"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/prd-comment-miner")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_classify_review_comments_bilingual() -> None:
    comments = [
        {"id": "C1", "section": "Auth", "text": "Blocker: missing rollback plan."},
        {"id": "C2", "section": "UI", "text": "Should we rename this button?"},
        {"id": "C3", "section": "API", "text": "已解决，感谢！"},
    ]
    res = handle_tool("classify_review_comments", {"comments": comments})["result"]
    assert res["counts"] == {"blocking": 1, "open": 1, "resolved": 1}
    assert res["open_items"][0]["is_question"] is True


def test_group_comments_by_section() -> None:
    comments = [
        {"id": "C1", "section": "Auth", "text": "Blocker: security gap in token refresh."},
        {"id": "C2", "section": "Auth", "text": "Clarify timeout?"},
        {"id": "C3", "section": "Copy", "text": "LGTM, approved!"},
    ]
    res = handle_tool("group_comments_by_section", {"comments": comments})["result"]
    assert res["section_count"] == 2
    assert res["hotspot_sections"] == ["Auth"]
    assert res["sections"][0]["section"] == "Auth"


def test_flag_stale_threads() -> None:
    comments = [
        {"id": "C1", "section": "Auth", "text": "Open question?", "age_days": 8},
        {"id": "C2", "section": "Auth", "text": "Resolved already", "status": "resolved", "age_days": 12},
        {"id": "C3", "section": "UI", "text": "Recent nit", "age_days": 1},
    ]
    res = handle_tool("flag_stale_threads", {"comments": comments, "stale_days": 5})["result"]
    assert res["stale_count"] == 1
    assert res["stale_threads"][0]["id"] == "C1"


def test_score_ship_readiness_verdicts() -> None:
    blocked = handle_tool("score_ship_readiness", {"comments": [{"text": "Blocker: cannot ship"}]})["result"]
    assert blocked["verdict"] == "blocked"

    cond = handle_tool("score_ship_readiness", {"comments": [{"text": "Minor question?", "age_days": 2}]})["result"]
    assert cond["verdict"] == "conditional"

    ready = handle_tool("score_ship_readiness", {"comments": [{"text": "LGTM, approved!"}]})["result"]
    assert ready["verdict"] == "ready"
    assert ready["readiness_score"] == 100.0


def test_render_prd_review_report_formats() -> None:
    comments = [
        {"id": "C1", "section": "Data", "author": "Alice", "text": "Blocker: missing migration check.", "age_days": 6},
    ]
    md = handle_tool("render_prd_review_report", {"comments": comments, "format": "markdown"})
    assert md["ok"] is True
    assert "# PRD Review Comment Synthesis" in md["result"]["markdown"]
    assert "## Blocking Items" in md["result"]["markdown"]

    js = handle_tool("render_prd_review_report", {"comments": comments, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_explicit_status_override() -> None:
    comments = [{"id": "C1", "text": "Blocker resolved now", "status": "resolved"}]
    res = handle_tool("classify_review_comments", {"comments": comments})["result"]
    assert res["counts"]["resolved"] == 1
    assert res["counts"]["blocking"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("classify_review_comments", {"comments": []})["ok"] is False
    assert handle_tool("render_prd_review_report", {"comments": [{"text": "ok"}], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "score_ship_readiness", "--args", json.dumps({"comments": [{"text": "Approved!"}]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["verdict"] == "ready"
