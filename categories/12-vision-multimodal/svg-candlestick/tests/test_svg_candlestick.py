"""Tests for svg-candlestick plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_candlestick as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

BARS = [
    {"date": "D1", "open": 100, "high": 104, "low": 98, "close": 103, "volume": 1200},
    {"date": "D2", "open": 103, "high": 105, "low": 100, "close": 101, "volume": 900},
    {"date": "D3", "open": 100, "high": 107, "low": 99, "close": 106, "volume": 1800},
    {"date": "D4", "open": 106, "high": 110, "low": 104, "close": 106.2, "volume": 1100},
    {"date": "D5", "open": 106, "high": 109, "low": 102, "close": 108, "volume": 1400},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-candlestick"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_validate_ohlc_bars() -> None:
    ok = mod.validate_ohlc_bars(BARS)
    assert ok["valid"] is True and ok["has_volume"] is True
    bad = mod.validate_ohlc_bars([{"date": "X", "open": 10, "high": 9, "low": 8, "close": 9}])
    assert bad["valid"] is False and bad["issue_count"] == 1


def test_compute_moving_averages() -> None:
    ma = mod.compute_moving_averages(BARS, sma_windows=[3], ema_windows=[3])
    assert ma["sma"]["SMA3"][0] is None and ma["sma"]["SMA3"][2] is not None
    assert ma["ema"]["EMA3"][2] is not None


def test_compute_ohlc_stats_patterns() -> None:
    st = mod.compute_ohlc_stats(BARS)
    assert st["period_return_pct"] == 8.0
    assert st["max_high"] == 110.0 and st["min_low"] == 98.0
    patterns = {s["pattern"] for s in st["signals"]}
    assert "doji" in patterns
    assert "bullish_engulfing" in patterns


def test_export_ohlc_summary() -> None:
    md = mod.export_ohlc_summary(BARS, limit=3)
    assert md["bar_count"] == 3
    assert "| D5 |" in md["markdown"]


def test_render_candlestick_svg_accessible() -> None:
    res = mod.render_candlestick_svg(
        BARS, title="DEMO <1D>", theme="dark", palette="colorblind", sma_windows=[2], ema_windows=[3]
    )
    assert res["accessible"] is True
    assert res["has_volume"] is True
    assert "&lt;1D&gt;" in res["svg"]
    assert "<polyline" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_ohlc_stats", {"bars": []})["ok"] is False
    assert mod.handle_tool("compute_ohlc_stats", {"bars": [["X", 10, 8, 9, 9]]})["ok"] is False
    assert mod.handle_tool("render_candlestick_svg", {"bars": BARS, "palette": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"bars": BARS})
    assert mod.main(["--tool", "compute_ohlc_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["bar_count"] == 5
