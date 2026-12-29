"""Tests for waf-ratelimit-sim plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sample_trace() -> list[dict]:
    events = []
    # Legitimate client: 3 requests spread over 10s
    for t in (0.0, 4.0, 8.0):
        events.append({"ts": t, "client": "198.51.100.10", "route": "/api/items", "label": "human"})
    # Bot burst: 12 requests in 2s
    for i in range(12):
        events.append({"ts": 1.0 + i * 0.15, "client": "203.0.113.42", "route": "/api/login", "label": "bot"})
    return events


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-waf-ratelimit-sim"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/waf-ratelimit-sim"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_simulate_sliding_window_blocks_bot_cleanly():
    res = handle_tool("simulate_sliding_window", {"events": _sample_trace(), "window_sec": 10, "max_requests": 3})
    assert res["ok"] is True
    m = res["result"]["metrics"]
    assert m["fp_humans_blocked"] == 0
    assert m["tp_bots_blocked"] == 9
    assert m["recall"] == 0.75


def test_simulate_sliding_window_with_ban_cooldown():
    evs = [{"ts": float(i), "client": "192.0.2.5", "label": "bot"} for i in range(6)]
    res = handle_tool("simulate_sliding_window", {"events": evs, "window_sec": 10, "max_requests": 2, "ban_sec": 30})
    assert res["result"]["metrics"]["blocked_count"] == 4


def test_simulate_token_bucket():
    res = handle_tool("simulate_token_bucket", {"events": _sample_trace(), "refill_rate": 0.5, "capacity": 3})
    assert res["ok"] is True
    m = res["result"]["metrics"]
    assert m["fp_humans_blocked"] == 0
    assert m["tp_bots_blocked"] >= 8


def test_simulate_fixed_window_boundary_burst():
    evs = [
        {"ts": 9.8, "client": "203.0.113.9", "label": "bot"},
        {"ts": 9.9, "client": "203.0.113.9", "label": "bot"},
        {"ts": 10.1, "client": "203.0.113.9", "label": "bot"},
        {"ts": 10.2, "client": "203.0.113.9", "label": "bot"},
    ]
    fw = handle_tool("simulate_fixed_window", {"events": evs, "window_sec": 10, "max_requests": 2})["result"]["metrics"]
    sw = handle_tool("simulate_sliding_window", {"events": evs, "window_sec": 10, "max_requests": 2})["result"]["metrics"]
    assert fw["blocked_count"] == 0
    assert sw["blocked_count"] == 2


def test_compare_algorithms():
    res = handle_tool("compare_algorithms", {"events": _sample_trace(), "window_sec": 10, "max_requests": 3})
    assert res["ok"] is True
    assert len(res["result"]["comparison"]) == 3
    assert res["result"]["recommended"] in ("sliding_window", "fixed_window", "token_bucket")


def test_tune_window_threshold():
    res = handle_tool("tune_window_threshold", {"events": _sample_trace(), "window_sec": 10, "candidates": [1, 2, 3, 5, 10], "max_fpr": 0.0})
    assert res["ok"] is True
    assert res["result"]["recommended_max_requests"] == 3
    assert res["result"]["best_metrics"]["false_positive_rate"] == 0.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("simulate_sliding_window", {"events": [], "window_sec": 10, "max_requests": 2})["ok"] is False
    assert handle_tool("simulate_token_bucket", {"events": _sample_trace(), "refill_rate": 0, "capacity": 2})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "compare_algorithms", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    payload = json.dumps({"events": _sample_trace(), "window_sec": 10, "max_requests": 3})
    assert main(["--tool", "simulate_sliding_window", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["algorithm"] == "sliding_window"
