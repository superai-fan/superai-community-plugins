"""Tests for superai-stream-dedup-ttl."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import stream_dedup_ttl as mod  # noqa: E402


def _events() -> list[dict]:
    return [
        {"id": "e1", "ts": 0},
        {"id": "e2", "ts": 5},
        {"id": "e1", "ts": 20},
        {"id": "e3", "ts": 100},
        {"id": "e2", "ts": 150},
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
    assert manifest["id"] == "superai-stream-dedup-ttl"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_simulate_dedup_window_ttl_and_eviction() -> None:
    res = mod.handle_tool("simulate_dedup_window", {"events": _events(), "ttl_sec": 60, "entry_bytes": 32})
    assert res["ok"] is True
    data = res["result"]
    assert data["duplicates_caught"] == 1
    assert data["duplicates_escaped"] == 1
    assert data["duplicate_catch_rate"] == 0.5

    capped = mod.handle_tool("simulate_dedup_window", {"events": _events(), "ttl_sec": 300, "max_entries": 1})
    assert capped["result"]["capacity_evicted_count"] > 0


def test_sweep_ttl_tradeoff() -> None:
    res = mod.handle_tool("sweep_ttl_tradeoff", {"events": _events(), "ttl_candidates_sec": [30, 100, 200]})
    assert res["ok"] is True
    assert res["result"]["recommended_ttl_sec"] == 200.0
    assert len(res["result"]["curve"]) == 3


def test_size_dedup_memory() -> None:
    res = mod.handle_tool("size_dedup_memory", {"events_per_sec": 100, "ttl_sec": 60, "entry_bytes": 64, "overhead_factor": 1.25})
    assert res["ok"] is True
    assert res["result"]["estimated_active_keys"] == 6000
    assert res["result"]["total_bytes_with_overhead"] == 480000


def test_profile_duplicate_lags() -> None:
    res = mod.handle_tool("profile_duplicate_lags", {"events": _events(), "target_catch_rate": 0.99})
    assert res["ok"] is True
    data = res["result"]
    assert data["duplicate_pairs"] == 2
    assert data["max_lag_sec"] == 145.0


def test_audit_dedup_policy() -> None:
    good = mod.handle_tool("audit_dedup_policy", {"policy": {"ttl_sec": 300, "max_entries": 50000, "hash_keys": True}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_dedup_policy", {"policy": {"ttl_sec": 0}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("simulate_dedup_window", {"events": [], "ttl_sec": 10})["ok"] is False
    assert mod.handle_tool("simulate_dedup_window", {"events": _events(), "ttl_sec": 0})["ok"] is False
    assert mod.handle_tool("size_dedup_memory", {"events_per_sec": 0, "ttl_sec": 60})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-stream-dedup-ttl"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"events_per_sec": 10, "ttl_sec": 60})
    assert mod.main(["--tool", "size_dedup_memory", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "size_dedup_memory", "--args", "{bad"]) == 2
