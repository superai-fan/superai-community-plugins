"""Tests for context-compress plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import context_compress as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-context-compress"
    assert manifest["slug"] == "context-compress"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/context-compress"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_fold_logs_repeats_and_stack_frames() -> None:
    raw = "\n".join([
        "2026-12-26T10:00:01Z INFO heartbeat ok",
        "2026-12-26T10:00:02Z INFO heartbeat ok",
        "2026-12-26T10:00:03Z INFO heartbeat ok",
        "Traceback (most recent call last):",
        '  File "a.py", line 1, in f1',
        '  File "b.py", line 2, in f2',
        '  File "c.py", line 3, in f3',
        '  File "d.py", line 4, in f4',
        '  File "e.py", line 5, in f5',
        '  File "f.py", line 6, in f6',
        "RuntimeError: failed",
    ])
    res = mod.fold_logs(raw, keep_stack_edge=1)
    assert res["repeated_lines_collapsed"] == 2
    assert res["stack_frames_folded"] == 4
    assert "[repeated 3x]" in res["folded_text"]
    assert "frames folded" in res["folded_text"]


def test_compress_context_preserves_headers_errors_metrics() -> None:
    lines = ["# Incident Report"]
    lines.extend([f"INFO routine background task iteration {i} completed normally." for i in range(30)])
    lines.append("ERROR database timeout after 950ms")
    lines.append("Memory usage reached 94% on worker pool.")
    doc = "\n".join(lines)
    res = mod.compress_context(doc, target_tokens=60)
    out = res["compressed_text"]
    assert "# Incident Report" in out
    assert "ERROR database timeout after 950ms" in out
    assert res["dropped_lines"] > 10
    assert res["telemetry"]["token_reduction_pct"] > 50.0


def test_extract_signals() -> None:
    doc = "# Title\nWARN retrying request\nERROR connection lost\nLatency 450ms\n"
    sig = mod.extract_signals(doc)
    assert sig["heading_count"] == 1
    assert sig["warning_count"] == 1
    assert sig["error_count"] == 1
    assert sig["metric_count"] == 1


def test_measure_compression() -> None:
    m = mod.measure_compression("a b c d e f g h", "a b")
    assert m["token_reduction_pct"] > 50.0
    assert m["original_bytes"] > m["compressed_bytes"]


def test_compress_context_small_noop() -> None:
    res = mod.compress_context("# Short\nAll ok.", target_tokens=200)
    assert res["dropped_lines"] == 0
    assert res["within_budget"] is True


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("extract_signals", {"text": "# H\nERROR boom"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("compress_context", {"text": "hi", "target_tokens": 2})["ok"] is False
    assert mod.handle_tool("fold_logs", {"text": "hi", "keep_stack_edge": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"text": "INFO ok\nINFO ok\nERROR fail"})
    assert mod.main(["--tool", "fold_logs", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["repeated_lines_collapsed"] == 1
