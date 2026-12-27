"""Tests for agent-trace-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import agent_trace_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-agent-trace-audit"
    assert manifest["slug"] == "agent-trace-audit"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/agent-trace-audit"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_jsonl_trace_recovers_bad_lines() -> None:
    raw = '{"span_id": "s1", "name": "plan", "latency_ms": 100}\n{bad json\n{"span_id": "s2", "name": "act", "latency_ms": 200}\n'
    res = mod.parse_jsonl_trace(raw)
    assert res["span_count"] == 2
    assert res["parse_error_count"] == 1


def test_audit_trace_detects_all_anomalies() -> None:
    spans = [
        {"span_id": "s1", "name": "llm", "kind": "llm", "latency_ms": 200, "input_tokens": 500, "output_tokens": 50},
        {"span_id": "s2", "parent_id": "ghost", "name": "search", "kind": "tool", "args": {"q": "x"}, "latency_ms": 150, "status": "error", "error": "timeout"},
        {"span_id": "s3", "name": "search", "kind": "tool", "args": {"q": "x"}, "latency_ms": 140, "status": "ok"},
        {"span_id": "s4", "name": "search", "kind": "tool", "args": {"q": "y"}, "latency_ms": 130, "status": "ok"},
        {"span_id": "s5", "name": "llm", "kind": "llm", "latency_ms": 800, "input_tokens": 2000, "output_tokens": 100},
    ]
    res = mod.audit_trace(spans=spans, blowup_ratio=2.5, loop_threshold=3)
    assert res["span_count"] == 5
    assert res["error_count"] == 1
    assert res["total_tokens"] == 2650
    types = {a["type"] for a in res["anomalies"]}
    assert {"orphan_span", "retry_loop", "redundant_tool_call", "context_blowup"} <= types
    assert res["hotspots"][0]["span_id"] == "s5"


def test_summarize_tools_aggregates_rates() -> None:
    spans = [
        {"name": "fetch", "kind": "tool", "latency_ms": 100, "status": "ok"},
        {"name": "fetch", "kind": "tool", "latency_ms": 300, "status": "error"},
        {"name": "plan", "kind": "llm", "latency_ms": 50, "status": "ok"},
    ]
    out = mod.summarize_tools(spans)
    assert out["tool_count"] == 2
    top = out["tools"][0]
    assert top["name"] == "fetch"
    assert top["error_rate"] == 0.5
    assert top["avg_latency_ms"] == 200.0


def test_compare_traces_deltas() -> None:
    b = {"span_count": 5, "total_latency_ms": 1000, "total_tokens": 3000, "error_count": 1, "anomaly_count": 2}
    c = {"span_count": 3, "total_latency_ms": 500, "total_tokens": 1500, "error_count": 0, "anomaly_count": 0}
    comp = mod.compare_traces(b, c)
    assert comp["improved"] is True
    assert comp["deltas"]["total_latency_ms"] == -500.0


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("audit_trace", {"spans": [{"name": "ok_step", "latency_ms": 10}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["result"]["total_latency_ms"] == 10.0

    assert mod.handle_tool("audit_trace", {})["ok"] is False
    assert mod.handle_tool("detect_anomalies", {"spans": [], "loop_threshold": 1})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"spans": [{"span_id": "1", "name": "step", "latency_ms": 50}]})
    assert mod.main(["--tool", "audit_trace", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["span_count"] == 1


def test_empty_trace_edge_case() -> None:
    res = mod.audit_trace(spans=[])
    assert res["span_count"] == 0
    assert res["error_rate"] == 0.0
    assert res["latency_p95_ms"] == 0.0
    assert res["anomaly_count"] == 0
