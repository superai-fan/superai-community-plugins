"""Tests for build-cache-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import build_cache_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-build-cache-audit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_analyze_cache_events_and_cascade() -> None:
    events = [
        {"step": "base", "hit": True, "duration_s": 12.0, "bytes": 500000},
        {"step": "deps", "hit": False, "duration_s": 40.0, "bytes": 200000},
        {"step": "build", "hit": False, "duration_s": 25.0, "bytes": 100000},
        {"step": "test", "hit": True, "duration_s": 18.0, "bytes": 50000},
    ]
    out = mod.handle_tool("analyze_cache_events", {"events": events})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    res = out["result"]
    assert res["hit_rate_pct"] == 50.0
    assert res["saved_s"] == 30.0
    assert res["wasted_s"] == 65.0
    assert res["cascade_miss_run"] == ["deps", "build"]


def test_parse_build_log_buildkit_lines() -> None:
    log = (
        "#4 [1/4] FROM python:3.12-slim CACHED\n"
        "#5 [2/4] RUN pip install -r requirements.txt 18.4s\n"
        "#6 [3/4] COPY src/ /app/src/ 0.3s\n"
    )
    out = mod.handle_tool("parse_build_log", {"log_text": log})
    assert out["ok"] is True
    assert out["result"]["event_count"] == 3
    assert out["result"]["events"][0]["hit"] is True
    assert out["result"]["events"][1]["duration_s"] == 18.4


def test_audit_cache_keys_flags_volatile_patterns() -> None:
    keys = [
        "pip-2026-12-26",
        "node-${github.sha}",
        "go-run_id-99",
        "base-image:latest",
        "deps-lockfile-digest-clean",
    ]
    out = mod.handle_tool("audit_cache_keys", {"keys": keys})
    assert out["ok"] is True
    assert out["result"]["volatile_count"] == 4
    kinds = {f["kind"] for f in out["result"]["findings"]}
    assert kinds == {"timestamp", "commit_sha", "volatile_id", "unpinned_tag"}


def test_rank_cache_fixes_orders_by_roi() -> None:
    events = [
        {"step": "tiny", "hit": False, "duration_s": 1.0},
        {"step": "deps", "hit": False, "duration_s": 50.0},
        {"step": "deps", "hit": False, "duration_s": 45.0},
    ]
    out = mod.handle_tool("rank_cache_fixes", {"events": events, "top_n": 1})
    assert out["ok"] is True
    assert out["result"]["fixes"][0]["step"] == "deps"


def test_compare_snapshots_improved() -> None:
    base = [{"step": "deps", "hit": False, "duration_s": 40.0}, {"step": "build", "hit": False, "duration_s": 20.0}]
    cand = [{"step": "deps", "hit": True, "duration_s": 40.0}, {"step": "build", "hit": False, "duration_s": 20.0}]
    out = mod.handle_tool("compare_snapshots", {"baseline": base, "candidate": cand})
    assert out["ok"] is True
    assert out["result"]["verdict"] == "improved"
    assert out["result"]["hit_rate_delta_pct"] == 50.0
    assert out["result"]["wasted_s_delta"] == -40.0


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("analyze_cache_events", {"events": []})["ok"] is False
    assert mod.handle_tool("parse_build_log", {"log_text": "random text"})["ok"] is False
    assert mod.handle_tool("audit_cache_keys", {"keys": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"keys": ["deps-2026-12-26"]})
    assert mod.main(["--tool", "audit_cache_keys", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["volatile_count"] == 1
