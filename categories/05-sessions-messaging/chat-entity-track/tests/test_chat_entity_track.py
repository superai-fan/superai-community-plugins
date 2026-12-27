"""Tests for superai-chat-entity-track."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-chat-entity-track"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/chat-entity-track")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_extract_turn_entities_typed() -> None:
    turns = [
        {"role": "pm", "text": "@Alice scheduled Project Atlas v2.1 for 2026-12-30 under PR-402."},
        {"role": "eng", "text": "Bob confirmed v2.1.1 hotfix is ready."},
    ]
    res = handle_tool("extract_turn_entities", {"turns": turns})["result"]
    eb = res["entities_by_type"]
    assert "Alice" in eb["person"]
    assert "Bob" in eb["person"]
    assert "Atlas" in eb["project"]
    assert "v2.1" in eb["version"]
    assert "2026-12-30" in eb["date"]
    assert "PR-402" in eb["ticket"]


def test_resolve_entity_aliases() -> None:
    aliases = {"Alice Mercer": ["Alice", "AM"], "Project Atlas": ["Atlas"]}
    res = handle_tool("resolve_entity_aliases", {"mentions": ["@Alice", "AM", "Atlas", "Bob"], "aliases": aliases})["result"]
    assert res["canonical_count"] == 3
    assert res["aliases_resolved"] == 3
    assert "Alice Mercer" in res["canonical_entities"]


def test_build_mention_timeline() -> None:
    turns = [
        {"role": "pm", "text": "@Alice owns Project Atlas v2.0."},
        {"role": "ops", "text": "Checking status."},
        {"role": "eng", "text": "@AM updated Project Atlas v2.0."},
    ]
    aliases = {"Alice Mercer": ["Alice", "AM"]}
    res = handle_tool("build_mention_timeline", {"turns": turns, "aliases": aliases})["result"]
    alice = next(r for r in res["timeline"] if r["entity"] == "Alice Mercer")
    assert alice["first_turn"] == 1
    assert alice["last_turn"] == 3
    assert alice["mention_count"] == 2


def test_detect_attribute_drift() -> None:
    updates = [
        {"turn": 1, "entity": "Atlas", "attribute": "release_date", "value": "2026-12-20"},
        {"turn": 3, "entity": "Project Atlas", "attribute": "release_date", "value": "2026-12-30"},
        {"turn": 2, "entity": "Atlas", "attribute": "owner", "value": "Alice"},
    ]
    aliases = {"Atlas": ["Project Atlas"]}
    res = handle_tool("detect_attribute_drift", {"updates": updates, "aliases": aliases})["result"]
    assert res["has_drift"] is True
    assert res["drift_count"] == 1
    assert res["drifts"][0]["initial_value"] == "2026-12-20"
    assert res["drifts"][0]["latest_value"] == "2026-12-30"


def test_render_entity_ledger_formats() -> None:
    turns = [{"role": "pm", "text": "@Alice kicked off Project Atlas v1.0."}]
    updates = [
        {"turn": 1, "entity": "Atlas", "attribute": "status", "value": "draft"},
        {"turn": 2, "entity": "Atlas", "attribute": "status", "value": "approved"},
    ]
    md = handle_tool("render_entity_ledger", {"turns": turns, "updates": updates, "format": "markdown"})
    assert md["ok"] is True
    assert "# Conversation Entity State Ledger" in md["result"]["markdown"]
    assert "Attribute Drift Alerts" in md["result"]["markdown"]

    js = handle_tool("render_entity_ledger", {"turns": turns, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_no_drift_when_consistent() -> None:
    updates = [
        {"turn": 1, "entity": "Beta", "attribute": "owner", "value": "Bob"},
        {"turn": 2, "entity": "Beta", "attribute": "owner", "value": "Bob"},
    ]
    res = handle_tool("detect_attribute_drift", {"updates": updates})["result"]
    assert res["has_drift"] is False
    assert res["drift_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_turn_entities", {"turns": []})["ok"] is False
    assert handle_tool("render_entity_ledger", {"turns": ["hi"], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "extract_turn_entities", "--args", json.dumps({"turns": ["@Lin shipped v3.0"]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["total_unique_entities"] >= 2
