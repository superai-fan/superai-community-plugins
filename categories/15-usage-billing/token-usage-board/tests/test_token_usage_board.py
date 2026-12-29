"""Tests for token-usage-board plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import token_usage_board as mod  # noqa: E402

SAMPLE_RECORDS = [
    {
        "date": "2026-01-01",
        "model": "model-a",
        "project": "core",
        "input_tokens": 1000,
        "output_tokens": 400,
        "cached_tokens": 250,
        "reasoning_tokens": 100,
        "cost_usd": 0.02,
    },
    {
        "date": "2026-01-02",
        "model": "model-a",
        "project": "core",
        "input_tokens": 1100,
        "output_tokens": 350,
        "cached_tokens": 550,
        "reasoning_tokens": 50,
        "cost_usd": 0.021,
    },
    {
        "date": "2026-01-03",
        "model": "model-b",
        "project": "ops",
        "input_tokens": 1050,
        "output_tokens": 300,
        "cached_tokens": 0,
        "reasoning_tokens": 0,
        "cost_usd": 0.018,
    },
    {
        "date": "2026-01-08",
        "model": "model-b",
        "project": "ops",
        "input_tokens": 9000,
        "output_tokens": 3000,
        "cached_tokens": 1000,
        "reasoning_tokens": 500,
        "cost_usd": 0.25,
    },
]


def test_rollup_totals_and_dimensions() -> None:
    res = mod.handle_tool("rollup_usage", {"records": SAMPLE_RECORDS, "moving_avg_window": 2})
    assert res["ok"] is True
    data = res["result"]
    assert data["totals"]["input_tokens"] == 12150
    assert data["totals"]["output_tokens"] == 4050
    assert data["totals"]["cached_tokens"] == 1800
    assert data["totals"]["reasoning_tokens"] == 650
    assert data["totals"]["total_tokens"] == 16850
    assert len(data["daily"]) == 4
    assert len(data["weekly"]) == 2
    assert data["by_model"][0]["key"] == "model-b"
    assert data["trends"]["peak_day"] == "2026-01-08"


def test_render_dashboard_markdown_and_svg_escaped() -> None:
    res = mod.handle_tool(
        "render_dashboard",
        {
            "records": SAMPLE_RECORDS,
            "group_by": "project",
            "title": "Usage <Board> & Stats",
            "metric": "cost_usd",
        },
    )
    assert res["ok"] is True
    out = res["result"]
    assert "| `ops` |" in out["markdown"]
    assert "<svg" in out["svg"] and "</svg>" in out["svg"]
    assert "Usage &lt;Board&gt; &amp; Stats" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_detect_usage_anomalies_finds_spike() -> None:
    res = mod.handle_tool(
        "detect_usage_anomalies",
        {"records": SAMPLE_RECORDS, "metric": "total_tokens", "z_threshold": 1.5},
    )
    assert res["ok"] is True
    anomalies = res["result"]["anomalies"]
    assert len(anomalies) == 1
    assert anomalies[0]["date"] == "2026-01-08"
    assert anomalies[0]["top_model"] == "model-b"


def test_empty_records_edge_case() -> None:
    res = mod.handle_tool("render_dashboard", {"records": []})
    assert res["ok"] is True
    assert res["result"]["summary"]["totals"]["total_tokens"] == 0
    assert "No usage records" in res["result"]["svg"]


def test_invalid_inputs_and_unknown_tool() -> None:
    assert mod.handle_tool("no_such_tool", {})["ok"] is False
    bad_neg = mod.handle_tool(
        "rollup_usage",
        {"records": [{"date": "2026-01-01", "input_tokens": -5}]},
    )
    assert bad_neg["ok"] is False
    bad_date = mod.handle_tool(
        "rollup_usage",
        {"records": [{"date": "not-a-date", "input_tokens": 10}]},
    )
    assert bad_date["ok"] is False


def test_cli_main_list_and_invoke(capsys) -> None:
    rc_list = mod.main(["--list-tools"])
    assert rc_list == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-token-usage-board"
    assert len(listed["tools"]) == 3

    rc_run = mod.main(["--tool", "rollup_usage", "--args", json.dumps({"records": SAMPLE_RECORDS[:1]})])
    assert rc_run == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["totals"]["total_tokens"] == 1500


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-token-usage-board"
    assert manifest["category"] == "用量与计费"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["homepage"] == "https://superai.fan/plugins/token-usage-board"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14
