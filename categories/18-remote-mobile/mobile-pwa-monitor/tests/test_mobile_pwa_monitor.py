"""Tests for mobile-pwa-monitor."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import mobile_pwa_monitor as mod  # noqa: E402


def test_manifest_fields() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-mobile-pwa-monitor"
    assert manifest["category"] == "远程与移动端"
    assert manifest["execution_mode"] == "local_bridge"


def test_build_pwa_manifest_valid_and_rejects_external_url() -> None:
    res = mod.handle_tool(
        "build_pwa_manifest",
        {
            "name": "SuperAI Mobile Monitor",
            "short_name": "Monitor",
            "icons": [{"src": "/icons/app-192.png", "sizes": "192x192", "type": "image/png"}],
        },
    )
    assert res["ok"] is True
    assert res["result"]["manifest"]["display"] == "standalone"
    assert res["result"]["warnings"] == []

    bad = mod.handle_tool(
        "build_pwa_manifest",
        {"name": "Bad", "short_name": "Bad", "start_url": "https://host.example.test/evil"},
    )
    assert bad["ok"] is False


def test_build_sw_policy_blueprint() -> None:
    res = mod.handle_tool(
        "build_sw_policy",
        {
            "cache_version": "v2.1",
            "routes": [{"prefix": "/assets/", "strategy": "cache-first", "max_entries": 40}],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["cache_name"] == "pwa-monitor-v2.1"
    assert "cache-first" in data["blueprint_js"]
    assert "https://" not in data["blueprint_js"]


def test_evaluate_metric_alerts() -> None:
    res = mod.handle_tool(
        "evaluate_metric_alerts",
        {
            "metrics": {"cpu_pct": 92.5, "mem_pct": 78.0, "disk_pct": 40.0},
            "rules": [
                {"metric": "cpu_pct", "op": "gte", "warn": 75, "critical": 90},
                {"metric": "mem_pct", "op": "gt", "warn": 70, "critical": 95},
                {"metric": "disk_pct", "op": "gt", "warn": 80, "critical": 90},
            ],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["overall_status"] == "critical"
    assert data["critical_count"] == 1
    assert data["warn_count"] == 1
    assert data["ok_count"] == 1


def test_evaluate_alerts_missing_and_bad_op() -> None:
    missing = mod.evaluate_metric_alerts({}, [{"metric": "latency_ms", "op": "gt", "warn": 100}])
    assert missing["checks"][0]["status"] == "missing"

    bad = mod.handle_tool(
        "evaluate_metric_alerts",
        {"metrics": {"a": 1}, "rules": [{"metric": "a", "op": "invalid"}]},
    )
    assert bad["ok"] is False


def test_render_status_cards_self_contained() -> None:
    res = mod.handle_tool(
        "render_status_cards_html",
        {
            "title": "Cluster <Mobile>",
            "cards": [
                {"label": "CPU", "value": "92", "unit": "%", "status": "critical", "history": [40, 60, 82, 92]},
                {"label": "Temp", "value": "48", "unit": "C", "status": "ok", "history": [45, 46, 48]},
            ],
        },
    )
    assert res["ok"] is True
    doc = res["result"]["html"]
    assert "Cluster &lt;Mobile&gt;" in doc
    assert "<polyline" in doc
    assert "<script" not in doc.lower()
    assert "<link" not in doc.lower()
    assert "<iframe" not in doc.lower()


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "unknown_x", "--args", "{}"]) == 1
