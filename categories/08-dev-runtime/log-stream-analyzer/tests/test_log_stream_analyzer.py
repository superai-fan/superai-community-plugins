"""Unit tests for log-stream-analyzer."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import log_stream_analyzer as mod  # noqa: E402


MIXED_LOG = """{"timestamp":"2026-03-01T10:00:01Z","level":"info","service":"auth","message":"started"}
{"timestamp":"2026-03-01T10:00:05Z","level":"error","service":"auth","message":"login failed for user 1001"}
{"timestamp":"2026-03-01T10:00:09Z","level":"error","service":"auth","message":"login failed for user 2002"}
Mar  1 10:00:12 edge-01 nginx[42]: WARNING upstream timeout
2026-03-01T10:00:15Z ERROR worker: job failed
Traceback (most recent call last):
  File "worker.py", line 18, in run
ValueError: bad payload
2026-03-01T10:00:20Z ERROR worker: job failed
Traceback (most recent call last):
  File "worker.py", line 18, in run
ValueError: another bad payload
"""


def test_parse_mixed_log_formats() -> None:
    entries = mod.parse_log_entries(MIXED_LOG)
    assert len(entries) == 6
    formats = {e["format"] for e in entries}
    assert formats == {"json", "syslog", "plain"}
    assert entries[3]["service"] == "nginx"
    assert entries[3]["level"] == "WARNING"


def test_error_signature_normalization() -> None:
    resp = mod.handle_tool("analyze_log_stream", {"log_text": MIXED_LOG})
    assert resp["ok"] is True
    data = resp["result"]
    assert data["total_entries"] == 6
    assert data["level_counts"]["ERROR"] == 4
    top_err = {item["signature"]: item["count"] for item in data["top_errors"]}
    assert top_err["login failed for user <N>"] == 2


def test_group_stack_traces() -> None:
    resp = mod.handle_tool("group_stack_traces", {"log_text": MIXED_LOG})
    assert resp["ok"] is True
    assert resp["result"]["group_count"] == 1
    grp = resp["result"]["groups"][0]
    assert grp["exception_type"] == "ValueError"
    assert grp["count"] == 2
    assert grp["services"] == ["worker"]


def test_detect_anomaly_spike() -> None:
    lines = []
    for minute in range(5):
        lines.append(f"2026-03-01T10:0{minute}:00Z INFO api: ok")
    for sec in range(5):
        lines.append(f"2026-03-01T10:04:0{sec}Z ERROR api: boom {sec}")
    resp = mod.handle_tool(
        "analyze_log_stream",
        {"log_text": "\n".join(lines), "bucket_seconds": 60, "z_threshold": 1.2, "min_spike_errors": 3},
    )
    assert resp["ok"] is True
    spikes = resp["result"]["anomaly_spikes"]
    assert len(spikes) == 1
    assert spikes[0]["error_count"] == 5
    assert spikes[0]["bucket_start"] == "2026-03-01T10:04:00Z"


def test_render_log_summary() -> None:
    resp = mod.handle_tool("render_log_summary", {"log_text": MIXED_LOG, "top_n": 3})
    assert resp["ok"] is True
    md = resp["result"]["markdown"]
    assert "# Log Stream Diagnostic Summary" in md
    assert "[!ERROR]" in md
    assert "ValueError" in md


def test_empty_and_invalid_inputs() -> None:
    res = mod.analyze_logs("")
    assert res["total_entries"] == 0
    assert res["error_rate"] == 0.0
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("analyze_log_stream", {})["ok"] is False
    assert mod.handle_tool("analyze_log_stream", {"log_text": "ok", "bucket_seconds": 0})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "analyze_log_stream", "--args", '{"log_text":"[INFO] hello"}']) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["level_counts"]["INFO"] == 1


def test_manifest_schema_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "log-stream-analyzer"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
