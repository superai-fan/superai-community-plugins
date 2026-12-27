"""Tests for digest-batch-pack plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import digest_batch_pack as mod


def _sample_alerts() -> list[dict]:
    return [
        {"project": "api", "category": "http", "severity": "high", "title": "5xx spike", "message": "Pod A 502", "timestamp": "2026-12-26T23:10:00Z"},
        {"project": "api", "category": "http", "severity": "high", "title": "5xx spike", "message": "Pod B 502", "timestamp": "2026-12-26T23:20:00Z"},
        {"project": "db", "category": "storage", "severity": "critical", "title": "Replica lag", "timestamp": "2026-12-26T23:30:00Z"},
        {"project": "web", "category": "build", "severity": "info", "title": "Deploy done", "timestamp": "2026-12-26T10:00:00Z"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-digest-batch-pack"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_deduplicate_alerts_collapses_bursts() -> None:
    res = mod.deduplicate_alerts(_sample_alerts())
    assert res["input_count"] == 4
    assert res["collapsed_count"] == 3
    assert res["duplicates_removed"] == 1
    assert res["reduction_pct"] == 25.0
    spike = next(i for i in res["items"] if i["title"] == "5xx spike")
    assert spike["count"] == 2
    assert len(spike["sample_messages"]) == 2


def test_deduplicate_respects_time_window() -> None:
    alerts = [
        {"project": "api", "severity": "high", "title": "Timeout", "timestamp": "2026-12-26T10:00:00Z"},
        {"project": "api", "severity": "high", "title": "Timeout", "timestamp": "2026-12-26T14:00:00Z"},
    ]
    res = mod.deduplicate_alerts(alerts, window_seconds=1800)
    assert res["collapsed_count"] == 2


def test_apply_quiet_hours_overnight_and_bypass() -> None:
    res = mod.apply_quiet_hours(_sample_alerts(), quiet_start="22:00", quiet_end="08:00")
    assert res["priority_bypass_count"] == 1  # critical db alert
    assert res["immediate_count"] == 2  # critical + daytime deploy
    assert res["deferred_count"] == 2  # two high alerts at 23:10/23:20


def test_batch_into_digests_splits_correctly() -> None:
    alerts = [{"project": "api", "severity": "warning", "title": f"Warn {i}"} for i in range(5)]
    res = mod.batch_into_digests(alerts, group_by="project", max_per_batch=2)
    assert res["batch_count"] == 3
    assert res["batches"][0]["item_count"] == 2
    assert res["batches"][2]["item_count"] == 1


def test_render_digest_markdown_bilingual_and_zh() -> None:
    md = mod.render_digest_markdown(_sample_alerts(), title="Ops Digest", locale="bilingual", group_by="severity")
    assert "×2" in md["content"]
    assert "Raw / 原始: 4" in md["content"]

    zh = mod.render_digest_markdown([], title="空摘要", locale="zh")
    assert "无待处理通知" in zh["content"]


def test_render_digest_text() -> None:
    txt = mod.render_digest_text(_sample_alerts(), title="Alert Summary", group_by="project")
    assert "Alert Summary (4 -> 3 items, -25.0%)" in txt["content"]
    assert "(x2)" in txt["content"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("apply_quiet_hours", {"notifications": [], "quiet_start": "25:00"})["ok"] is False
    assert mod.handle_tool("batch_into_digests", {"notifications": [], "group_by": "invalid"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"notifications": _sample_alerts()})
    assert mod.main(["--tool", "deduplicate_alerts", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["collapsed_count"] == 3
