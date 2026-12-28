"""Tests for rss-digest-mailer plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import rss_digest_mailer as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rss-digest-mailer"
    assert manifest["category"] == "通知与集成"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_deduplicate_items_removes_similar_titles() -> None:
    resp = mod.handle_tool(
        "deduplicate_items",
        {
            "items": [
                {"title": "Python 3.12 security patch released"},
                {"title": "Python 3.12 security patch released today"},
                {"title": "Weekly community meetup notes"},
            ],
            "similarity_threshold": 0.7,
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["kept_count"] == 2
    assert resp["result"]["removed_count"] == 1


def test_build_digest_groups_and_scores() -> None:
    resp = mod.handle_tool(
        "build_digest",
        {
            "keywords": ["agent", "mcp"],
            "reference_time": "2026-12-26T12:00:00Z",
            "items": [
                {
                    "title": "New MCP Agent protocol guide",
                    "summary": "Deep dive on agent workflows.",
                    "topic": "ai",
                    "published_at": "2026-12-26T08:00:00Z",
                },
                {
                    "title": "Old release recap",
                    "summary": "Minor fixes.",
                    "topic": "ai",
                    "published_at": "2026-12-01T08:00:00Z",
                },
                {
                    "title": "Zero-trust checklist update",
                    "summary": "Updated review gates.",
                    "topic": "security",
                },
            ],
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["topic_count"] == 2
    ai_sec = next(sec for sec in res["topics"] if sec["topic"] == "ai")
    assert ai_sec["items"][0]["title"] == "New MCP Agent protocol guide"
    assert ai_sec["items"][0]["score"] > ai_sec["items"][1]["score"]


def test_render_digest_draft_self_contained_and_escaped() -> None:
    resp = mod.handle_tool(
        "render_digest_draft",
        {
            "title": "Weekly Digest / 每周摘要",
            "items": [
                {
                    "title": "Release <1.0> & Notes",
                    "summary": "No external assets included.",
                    "topic": "releases",
                    "source": "internal-feed",
                }
            ],
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    html_out = res["html"]
    assert res["self_contained"] is True
    assert "<script" not in html_out.lower()
    assert "http://" not in html_out.lower()
    assert "https://" not in html_out.lower()
    assert "&lt;1.0&gt;" in html_out
    assert "Release <1.0> & Notes" in res["plain_text"]


def test_validation_errors() -> None:
    assert mod.handle_tool("deduplicate_items", {"items": "bad"})["ok"] is False
    assert mod.handle_tool("deduplicate_items", {"items": [], "similarity_threshold": 0.01})["ok"] is False
    assert mod.handle_tool("build_digest", {"items": [], "max_per_topic": 0})["ok"] is False
    assert mod.handle_tool("missing", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-rss-digest-mailer"

    rc = mod.main([
        "--tool",
        "render_digest_draft",
        "--args",
        json.dumps({"items": [{"title": "Daily Note", "topic": "ops"}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "Daily Note" in out["result"]["plain_text"]
