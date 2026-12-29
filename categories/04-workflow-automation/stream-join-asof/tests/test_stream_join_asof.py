"""Tests for superai-stream-join-asof."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import stream_join_asof as mod  # noqa: E402


def _left() -> list[dict]:
    return [
        {"ts": 10, "key": "a", "qty": 1},
        {"ts": 25, "key": "a", "qty": 2},
        {"ts": 15, "key": "b", "qty": 3},
    ]


def _right() -> list[dict]:
    return [
        {"ts": 8, "key": "a", "px": 100},
        {"ts": 22, "key": "a", "px": 105},
        {"ts": 30, "key": "a", "px": 110},
        {"ts": 1, "key": "b", "px": 50},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == "superai-stream-join-asof"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_asof_join_backward_forward_nearest() -> None:
    bw = mod.handle_tool("asof_join", {"left": _left(), "right": _right(), "key_field": "key", "direction": "backward", "tolerance": 5})
    assert bw["ok"] is True
    assert bw["result"]["matched_count"] == 2
    assert bw["result"]["rows"][0]["right_px"] == 100
    assert bw["result"]["rows"][1]["right_px"] == 105

    fw = mod.handle_tool("asof_join", {"left": [{"ts": 24, "key": "a"}], "right": _right(), "key_field": "key", "direction": "forward", "tolerance": 10})
    assert fw["result"]["rows"][0]["right_px"] == 110

    nr = mod.handle_tool("asof_join", {"left": [{"ts": 27, "key": "a"}], "right": _right(), "key_field": "key", "direction": "nearest", "tolerance": 5})
    assert nr["result"]["rows"][0]["right_px"] == 110


def test_sweep_tolerance() -> None:
    res = mod.handle_tool("sweep_tolerance", {"left": _left(), "right": _right(), "key_field": "key", "tolerances": [1, 5, 20]})
    assert res["ok"] is True
    rates = [c["match_rate"] for c in res["result"]["curve"]]
    assert rates[0] <= rates[1] <= rates[2]


def test_profile_join_lag() -> None:
    res = mod.handle_tool("profile_join_lag", {"left": _left(), "right": _right(), "key_field": "key", "tolerance": 20})
    assert res["ok"] is True
    assert res["result"]["match_rate"] == 1.0
    assert res["result"]["max_delta"] == 14.0


def test_check_stream_order() -> None:
    unsorted = [{"ts": 10, "key": "a"}, {"ts": 5, "key": "a"}]
    res = mod.handle_tool("check_stream_order", {"left": unsorted, "right": _right(), "key_field": "key"})
    assert res["result"]["left_sorted"] is False
    assert res["result"]["right_sorted"] is True


def test_audit_asof_config() -> None:
    good = mod.handle_tool("audit_asof_config", {"config": {"direction": "backward", "tolerance": 10, "key_field": "sym", "is_backtest": True}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_asof_config", {"config": {"direction": "forward", "is_backtest": True}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("asof_join", {"left": [], "right": [], "direction": "bad"})["ok"] is False
    assert mod.handle_tool("asof_join", {"left": [], "right": [], "tolerance": -1})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-stream-join-asof"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"left": [{"ts": 10}], "right": [{"ts": 8, "v": 1}]})
    assert mod.main(["--tool", "asof_join", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "asof_join", "--args", "{bad"]) == 2
