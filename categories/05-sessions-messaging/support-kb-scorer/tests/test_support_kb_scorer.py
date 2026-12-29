"""Tests for superai-support-kb-scorer."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-support-kb-scorer"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/support-kb-scorer")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_score_resolution_clarity_publish_ready_and_weak() -> None:
    good = handle_tool(
        "score_resolution_clarity",
        {"thread": {"id": "T1", "question": "API 401", "resolution": "Root cause: expired API token. 1. Open settings and regenerate token. 2. Verify request returns 200."}},
    )["result"]
    assert good["clarity_score"] == 100.0
    assert good["tier"] == "publish_ready"

    weak = handle_tool(
        "score_resolution_clarity",
        {"thread": {"id": "T2", "question": "Broken", "resolution": "Fixed on our side, DM me."}},
    )["result"]
    assert weak["tier"] == "needs_rewrite"
    assert "self_contained" in weak["missing"]


def test_find_undocumented_repeats() -> None:
    threads = [
        {"id": "T1", "question": "How to reset webhook signing key", "resolution": "Root cause: rotated key. 1. Regenerate. 2. Verify.", "handle_min": 20},
        {"id": "T2", "question": "Reset webhook signing key steps", "resolution": "Regenerate signing key.", "handle_min": 15},
        {"id": "T3", "question": "Download monthly invoice PDF", "resolution": "Click invoices.", "handle_min": 5},
    ]
    kb = [{"id": "KB1", "title": "Download invoice PDF", "body": "Open billing to download monthly invoice PDF."}]
    res = handle_tool("find_undocumented_repeats", {"threads": threads, "kb_articles": kb})["result"]
    assert res["undocumented_count"] == 2
    assert res["cluster_count"] == 1
    assert res["clusters"][0]["ticket_count"] == 2


def test_prioritize_kb_backlog() -> None:
    threads = [
        {"id": "T1", "question": "Webhook signing key reset", "resolution": "Root cause: expired key. 1. Open webhooks. 2. Verify 200.", "handle_min": 30},
        {"id": "T2", "question": "Reset webhook signing key", "resolution": "Regenerate in dashboard.", "handle_min": 25},
        {"id": "T3", "question": "SSO certificate expired", "resolution": "Upload new cert.", "handle_min": 10},
    ]
    res = handle_tool("prioritize_kb_backlog", {"threads": threads, "kb_articles": []})["result"]
    assert res["backlog_count"] == 2
    assert res["backlog"][0]["priority"] == "p0"
    assert res["backlog"][0]["authoring_effort"] == "low"


def test_audit_thread_kb_batch() -> None:
    threads = [
        {"id": "T1", "resolution": "Root cause: cache stale. 1. Flush cache. 2. Verify 200."},
        {"id": "T2", "resolution": "DM me"},
    ]
    res = handle_tool("audit_thread_kb_batch", {"threads": threads})["result"]
    assert res["publish_ready_count"] == 1
    assert res["publish_ready_ratio"] == 0.5


def test_render_kb_backlog_report_formats() -> None:
    threads = [{"id": "T1", "question": "Passkey setup", "resolution": "Root cause: missing key. 1. Click enroll. 2. Verify login.", "handle_min": 15}]
    md = handle_tool("render_kb_backlog_report", {"threads": threads, "format": "markdown"})
    assert md["ok"] is True
    assert "# Support KB Backlog Report" in md["result"]["markdown"]

    js = handle_tool("render_kb_backlog_report", {"threads": threads, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_all_documented_returns_empty_backlog() -> None:
    threads = [{"id": "T1", "question": "Billing invoice PDF", "resolution": "Go to billing."}]
    kb = [{"id": "KB1", "title": "Billing invoice PDF", "body": "Download PDF invoice."}]
    res = handle_tool("prioritize_kb_backlog", {"threads": threads, "kb_articles": kb})["result"]
    assert res["backlog_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_thread_kb_batch", {"threads": []})["ok"] is False
    assert handle_tool("render_kb_backlog_report", {"threads": [{"id": "1"}], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "score_resolution_clarity", "--args", json.dumps({"thread": {"id": "1", "resolution": "因为缓存过期，步骤：1. 清理缓存 2. 验证恢复正常。"}})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["tier"] == "publish_ready"
