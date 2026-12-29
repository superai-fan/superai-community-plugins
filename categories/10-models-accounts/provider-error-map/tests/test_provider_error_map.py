"""Tests for provider-error-map plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import provider_error_map as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-provider-error-map"
    assert manifest["slug"] == "provider-error-map"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/provider-error-map"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_classify_openai_rate_limit_and_quota() -> None:
    rl = mod.classify_error(
        provider="openai",
        status_code=429,
        headers={"Retry-After": "15"},
        body={"error": {"code": "rate_limit_exceeded", "message": "Rate limit reached"}},
    )
    assert rl["canonical_code"] == "rate_limit"
    assert rl["retryable"] is True
    assert rl["retry_after"]["delay_seconds"] == 15.0
    assert rl["retry_plan"]["delay_source"] == "retry_after"

    q = mod.classify_error(
        provider="openai",
        status_code=429,
        body={"error": {"code": "insufficient_quota", "message": "You exceeded your current quota."}},
    )
    assert q["canonical_code"] == "quota"
    assert q["retryable"] is False
    assert q["action"] == "fallback_provider"


def test_classify_anthropic_and_gemini_payloads() -> None:
    ant = mod.classify_error(
        provider="auto",
        status_code=529,
        body={"error": {"type": "overloaded_error", "message": "Overloaded"}},
    )
    assert ant["provider"] == "anthropic"
    assert ant["canonical_code"] == "server_5xx"
    assert ant["retryable"] is True

    gem = mod.classify_error(
        provider="auto",
        status_code=429,
        body={
            "error": {
                "status": "RESOURCE_EXHAUSTED",
                "message": "Quota exceeded",
                "details": [{"retryDelay": "22s"}],
            }
        },
    )
    assert gem["provider"] == "gemini"
    assert gem["canonical_code"] == "rate_limit"
    assert gem["retry_after"]["delay_seconds"] == 22.0


def test_classify_sanitizes_embedded_keys_and_context_overflow() -> None:
    fake = "s" + "k-" + "demo1234567890"
    res = mod.classify_error(
        status_code=401,
        body=f"Incorrect key provided: {fake}",
    )
    assert res["canonical_code"] == "auth"
    assert fake not in res["sanitized_message"]
    assert "<REDACTED_KEY>" in res["sanitized_message"]

    ctx = mod.classify_error(status_code=400, body={"error": {"message": "prompt is too long"}})
    assert ctx["canonical_code"] == "context_overflow"
    assert ctx["action"] == "compact_context"


def test_parse_retry_after_formats() -> None:
    assert mod.parse_retry_after("12")["delay_seconds"] == 12.0
    assert mod.parse_retry_after("500ms")["delay_seconds"] == 0.5
    assert mod.parse_retry_after("2m")["delay_seconds"] == 120.0
    assert mod.parse_retry_after(999, max_delay_seconds=60.0)["clamped"] is True
    dt_res = mod.parse_retry_after("Sat, 26 Dec 2026 11:00:30 GMT", now_iso="2026-12-26T11:00:00Z")
    assert dt_res["parsed"] is True
    assert dt_res["delay_seconds"] == 30.0
    assert mod.parse_retry_after("invalid-date")["parsed"] is False


def test_plan_retry_strategy_exhaustion() -> None:
    p1 = mod.plan_retry_strategy("server_5xx", attempt=1, max_attempts=3, base_delay_seconds=2.0, jitter_ratio=0.0)
    assert p1["should_retry"] is True
    assert p1["recommended_delay_seconds"] == 2.0

    p3 = mod.plan_retry_strategy("server_5xx", attempt=3, max_attempts=3, base_delay_seconds=2.0)
    assert p3["should_retry"] is False
    assert p3["action"] == "fallback_provider"


def test_batch_summarize_errors_and_taxonomy() -> None:
    events = [
        {"provider": "openai", "status_code": 429, "body": {"error": {"message": "rate_limit"}}},
        {"provider": "openai", "status_code": 429, "body": {"error": {"message": "too many requests"}}},
        {"provider": "local", "status_code": 500, "body": "connection refused"},
    ]
    summary = mod.batch_summarize_errors(events)
    assert summary["total_events"] == 3
    assert summary["retryable_count"] == 3
    assert summary["dominant_code"] == "rate_limit"
    assert summary["counts_by_provider"] == {"openai": 2, "local": 1}

    tax = mod.list_error_taxonomy()
    assert tax["total_codes"] >= 10
    assert "safety" in tax["taxonomy"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("list_error_taxonomy", {})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "list_error_taxonomy"

    assert mod.handle_tool("plan_retry_strategy", {"canonical_code": "auth", "attempt": 0})["ok"] is False
    assert mod.handle_tool("plan_retry_strategy", {"canonical_code": "auth", "jitter_ratio": 0.9})["ok"] is False
    assert mod.handle_tool("classify_error", {"status_code": "429"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"status_code": 429, "headers": {"Retry-After": "8"}})
    assert mod.main(["--tool", "classify_error", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["canonical_code"] == "rate_limit"
