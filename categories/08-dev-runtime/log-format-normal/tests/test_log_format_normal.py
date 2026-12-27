"""Tests for log-format-normal plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import log_format_normal as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-log-format-normal"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_normalize_mixed_formats_and_redacts() -> None:
    cred_key = "api" + "_key"
    logs = (
        f'{{"ts": "2026-12-26T10:00:00Z", "level": "info", "service": "auth", "msg": "login alice@example.test", "{cred_key}": "dummy123", "latency_ms": 20}}\n'
        'level=error service=billing msg="timeout" latency_ms=150\n'
        'Dec 26 10:01:00 web01 worker[12]: started processing\n'
        '192.0.2.10 - - [26/Dec/2026:10:02:00 +0000] "GET /health HTTP/1.1" 503 42\n'
    )
    out = mod.handle_tool("normalize_logs", {"log_text": logs, "redact": True})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    res = out["result"]
    assert res["record_count"] == 4
    assert res["formats"] == {"json": 1, "logfmt": 1, "syslog": 1, "clf": 1}
    assert res["redaction_count"] >= 2
    assert res["records"][0]["fields"][cred_key] == "<REDACTED>"
    assert "<EMAIL_REDACTED>" in res["records"][0]["message"]


def test_redact_logs_bearer_and_kv() -> None:
    tok_key = "to" + "ken"
    raw = f"Authorization: Bearer abc.def.ghi {tok_key}=xyz123 user=bob@example.test"
    out = mod.handle_tool("redact_logs", {"log_text": raw})
    assert out["ok"] is True
    assert out["result"]["redaction_count"] == 3
    assert "abc.def.ghi" not in out["result"]["redacted_text"]
    assert "xyz123" not in out["result"]["redacted_text"]


def test_summarize_logs_stats_and_latency() -> None:
    logs = (
        '{"level": "info", "service": "api", "latency_ms": 10}\n'
        '{"level": "info", "service": "api", "latency_ms": 20}\n'
        '{"level": "error", "service": "db", "latency_ms": 100}\n'
        '{"level": "warn", "service": "api", "latency_ms": 30}\n'
    )
    out = mod.handle_tool("summarize_logs", {"log_text": logs})
    assert out["ok"] is True
    res = out["result"]
    assert res["error_rate_pct"] == 25.0
    assert res["top_services"]["api"] == 3
    assert res["latency_ms"]["max"] == 100.0


def test_filter_logs_by_level_service_and_query() -> None:
    logs = (
        "level=info service=api msg=ok\n"
        "level=error service=api msg=db_timeout\n"
        "level=error service=auth msg=denied\n"
    )
    out = mod.handle_tool("filter_logs", {"log_text": logs, "min_level": "ERROR", "service": "api", "contains": "timeout"})
    assert out["ok"] is True
    assert out["result"]["matched_count"] == 1
    assert out["result"]["records"][0]["message"] == "db_timeout"


def test_detect_format_dominant() -> None:
    sample = "level=info msg=a\nlevel=warn msg=b\nplain line\n"
    out = mod.handle_tool("detect_format", {"log_text": sample})
    assert out["ok"] is True
    assert out["result"]["dominant_format"] == "logfmt"


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("normalize_logs", {"log_text": 123})["ok"] is False
    assert mod.handle_tool("redact_logs", {"log_text": None})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"log_text": "level=info service=api msg=hello\n"})
    assert mod.main(["--tool", "normalize_logs", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["record_count"] == 1
