"""Tests for json-patch-stream plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import json_patch_stream as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-json-patch-stream"
    assert manifest["slug"] == "json-patch-stream"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/json-patch-stream"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_partial_open_string_and_containers() -> None:
    res = mod.parse_partial('{"title": "Hel', expected_keys=["title", "body"])
    assert res["valid_preview"] is True
    assert res["is_complete"] is False
    assert res["parsed"] == {"title": "Hel"}
    assert res["completion_pct"] == 50.0


def test_parse_partial_literals_and_pending_keys() -> None:
    r1 = mod.parse_partial('{"ok": tru')
    assert r1["parsed"] == {"ok": True}

    r2 = mod.parse_partial('{"a": 1, "b":')
    assert r2["parsed"] == {"a": 1, "b": None}

    r3 = mod.parse_partial('{"a": 1, "b"')
    assert r3["parsed"] == {"a": 1, "b": None}

    r4 = mod.parse_partial('{"arr": [1, 2,')
    assert r4["parsed"] == {"arr": [1, 2]}


def test_parse_partial_dangling_escape() -> None:
    res = mod.parse_partial('{"s": "abc\\')
    assert res["valid_preview"] is True
    assert res["parsed"] == {"s": "abc"}
    assert "dropped_dangling_escape" in res["repairs"]


def test_replay_chunks_tracks_deltas_and_completion() -> None:
    chunks = ['{"a": ', '1, ', '"b": "hi"}']
    rep = mod.replay_chunks(chunks, expected_keys=["a", "b"])
    assert rep["final_complete"] is True
    assert rep["complete_chunk"] == 2
    assert rep["final_parsed"] == {"a": 1, "b": "hi"}
    assert rep["stalled"] is False


def test_measure_completion_schema() -> None:
    schema = {"type": "object", "required": ["id", "name", "status"], "properties": {"id": {}, "name": {}, "status": {}}}
    m = mod.measure_completion('{"id": 1, "name": "x', schema)
    assert m["completion_pct"] == 66.67
    assert m["missing_keys"] == ["status"]


def test_detect_stream_stall() -> None:
    st = mod.detect_stream_stall(["{", "x", "x", "x", "x"], repeat_threshold=3)
    assert st["stalled"] is True
    assert st["max_repeat_run"] == 4


def test_handle_tool_and_cli(capsys) -> None:
    assert mod.handle_tool("replay_chunks", {"chunks": []})["ok"] is False
    assert mod.handle_tool("detect_stream_stall", {"chunks": [], "repeat_threshold": 1})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"partial": '{"ok": true}'})
    assert mod.main(["--tool", "parse_partial", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["is_complete"] is True
