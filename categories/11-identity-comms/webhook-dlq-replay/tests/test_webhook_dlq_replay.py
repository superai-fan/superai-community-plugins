"""Tests for webhook-dlq-replay plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_dlq_replay as mod


def _events() -> list[dict]:
    return [
        {"id": "E1", "endpoint": "hook-billing", "status": 503, "timestamp": 1000, "causal_key": "ord-1", "seq": 1},
        {"id": "E2", "endpoint": "hook-billing", "status": 503, "timestamp": 1020, "causal_key": "ord-1", "seq": 2},
        {"id": "E3", "endpoint": "hook-billing", "status": 429, "timestamp": 1050, "causal_key": "ord-2", "seq": 1},
        {"id": "E4", "endpoint": "hook-legacy", "status": 404, "timestamp": 1060, "causal_key": "ord-3", "seq": 1},
        {"id": "E5", "endpoint": "hook-billing", "status": 500, "timestamp": 100, "causal_key": "ord-4", "seq": 1},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-dlq-replay"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_bucket_dlq_events() -> None:
    rep = mod.bucket_dlq_events(_events(), window_seconds=300)
    assert rep["total_events"] == 5
    assert rep["buckets"][0]["count"] == 2
    assert rep["buckets"][0]["status"] == 503
    assert rep["buckets"][0]["retryable"] is True


def test_filter_replay_candidates() -> None:
    res = mod.filter_replay_candidates(_events(), now_ts=1500, max_age_seconds=1000, superseded_ids=["E3"])
    assert res["replayable_count"] == 2
    assert res["skipped_count"] == 3
    assert res["skip_reasons"] == {"permanent_status": 1, "stale_expired": 1, "superseded": 1}


def test_plan_causal_replay_batches() -> None:
    plan = mod.plan_causal_replay_batches(_events(), batch_size=10, now_ts=1500, max_age_seconds=1000)
    assert plan["causal_waves"] == 2
    assert plan["replayable_count"] == 3
    assert plan["batches"][0]["event_ids"] == ["E1", "E3"]
    assert plan["batches"][1]["event_ids"] == ["E2"]


def test_estimate_replay_impact() -> None:
    plan = mod.plan_causal_replay_batches(_events(), batch_size=10, now_ts=1500, max_age_seconds=1000)
    imp = mod.estimate_replay_impact(plan["batches"], rate_limit_per_sec=10.0, avg_latency_ms=100.0, concurrency=4)
    assert imp["total_events"] == 3
    assert imp["waves"] == 2
    assert imp["bottleneck"] == "rate_limit"


def test_render_replay_plan_markdown() -> None:
    md = mod.render_replay_plan_markdown(_events(), now_ts=1500, title="DLQ Plan")
    assert "# DLQ Plan" in md["content"]
    assert "hook-billing" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("bucket_dlq_events", {"events": []})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "bucket_dlq_events", "--args", json.dumps({"events": _events()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_events"] == 5
