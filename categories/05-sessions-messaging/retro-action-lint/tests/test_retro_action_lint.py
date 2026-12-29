"""Tests for superai-retro-action-lint."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-retro-action-lint"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/retro-action-lint")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_lint_action_item_strong_and_weak() -> None:
    good = handle_tool(
        "lint_action_item",
        {"item": {"text": "Add automated alert when checkout p95 > 250ms", "owner": "Alice", "due": "2026-12-31", "verify_ref": "PR-412"}},
    )["result"]
    assert good["score"] == 100.0
    assert good["passed"] is True
    assert good["issues"] == []

    weak = handle_tool(
        "lint_action_item",
        {"item": {"text": "Be more careful during deploys", "owner": "team"}},
    )["result"]
    assert weak["passed"] is False
    assert "not_specific" in weak["issues"]
    assert "missing_single_owner" in weak["issues"]
    assert "missing_due_date" in weak["issues"]


def test_lint_action_item_multi_owner_and_string_input() -> None:
    multi = handle_tool("lint_action_item", {"item": {"text": "Add unit test suite", "owner": "Alice, Bob", "due": "Friday"}})["result"]
    assert "multiple_owners" in multi["issues"]

    raw = handle_tool("lint_action_item", {"item": "配置登录接口 p99 告警阈值 @Lin 2026-12-31 PR-99"})["result"]
    assert raw["checks"]["assignable"] is True
    assert raw["checks"]["time_bound"] is True
    assert raw["checks"]["verifiable"] is True


def test_lint_action_batch_metrics() -> None:
    items = [
        {"text": "Automate rollback test < 5min in CI", "owner": "Alice", "due": "2026-12-30", "verify_ref": "PR-10"},
        {"text": "Look into alerts", "owner": "tbd"},
    ]
    res = handle_tool("lint_action_batch", {"items": items})["result"]
    assert res["item_count"] == 2
    assert res["pass_count"] == 1
    assert res["dimension_pass_rates"]["assignable"] == 0.5


def test_dedupe_action_items_clusters() -> None:
    items = [
        {"text": "Add timeout alert rule for payment gateway", "owner": "Alice", "due": "2026-12-30", "verify_ref": "PR-1"},
        {"text": "Add payment gateway timeout alert rule", "owner": "Bob"},
        {"text": "Publish incident runbook for DNS outage", "owner": "Carol", "due": "2026-12-31"},
    ]
    res = handle_tool("dedupe_action_items", {"items": items, "threshold": 0.45})["result"]
    assert res["duplicate_cluster_count"] == 1
    assert res["unique_count"] == 2
    assert res["clusters"][0]["canonical_index"] == 0


def test_check_postmortem_balance() -> None:
    items = [
        {"text": "Automate canary rollback monitor", "owner": "Alice", "due": "2026-12-30"},
        {"text": "Add CI schema validation guardrail", "owner": "Alice", "due": "2026-12-30"},
        {"text": "Configure rate limit alerts", "owner": "Alice", "due": "2026-12-30"},
    ]
    res = handle_tool("check_postmortem_balance", {"items": items})["result"]
    assert res["systemic_ratio"] == 1.0
    assert res["status"] == "healthy"
    assert res["owner_skew_warning"] is True


def test_render_retro_lint_report_formats() -> None:
    items = [{"text": "Add circuit breaker test in CI", "owner": "Mei", "due": "2026-12-30", "verify_ref": "PR-88"}]
    md = handle_tool("render_retro_lint_report", {"items": items, "format": "markdown"})
    assert md["ok"] is True
    assert "# Retro Action SMART Lint Report" in md["result"]["markdown"]

    js = handle_tool("render_retro_lint_report", {"items": items, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("lint_action_batch", {"items": []})["ok"] is False
    assert handle_tool("render_retro_lint_report", {"items": ["a"], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "lint_action_item", "--args", json.dumps({"item": {"text": "Add 99% alert check", "owner": "Sam", "due": "2026-12-30"}})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["passed"] is True
