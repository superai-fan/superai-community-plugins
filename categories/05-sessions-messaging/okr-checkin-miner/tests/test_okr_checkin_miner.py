"""Tests for superai-okr-checkin-miner."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest = json.loads((Path(__file__).resolve().parent.parent / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-okr-checkin-miner"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/okr-checkin-miner")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_parse_checkin_entries_bilingual() -> None:
    updates = [
        {"owner": "Alice", "text": "KR1: 65% (+15%), confidence 0.8. No blockers."},
        {"owner": "Lin", "text": "KR2 进度 40% (+5%)，信心 6/10。阻塞：测试环境不稳定。需要协助排查网关。"},
    ]
    res = handle_tool("parse_checkin_entries", {"updates": updates})["result"]
    assert res["entry_count"] == 2
    first, second = res["entries"]
    assert first["kr_id"] == "KR1"
    assert first["progress_pct"] == 65.0
    assert first["progress_delta_pct"] == 15.0
    assert first["confidence"] == 0.8
    assert first["blocker_count"] == 0
    assert second["confidence"] == 0.6
    assert second["blocker_count"] == 1
    assert second["ask_count"] == 1


def test_extract_blockers_and_asks() -> None:
    updates = [
        {"owner": "Bob", "text": "KR1: 20%, blocked by legal sign-off. Need help from security."},
        {"owner": "Carol", "text": "KR2: 80%, confidence 0.9. No blockers."},
    ]
    res = handle_tool("extract_blockers_and_asks", {"updates": updates})["result"]
    assert res["blocker_count"] == 1
    assert res["ask_count"] == 1


def test_compute_checkin_deltas() -> None:
    prev = [
        {"owner": "Alice", "text": "KR1: 50%, confidence 0.8"},
        {"owner": "Bob", "text": "KR2: 30%, confidence 0.7"},
    ]
    curr = [
        {"owner": "Alice", "text": "KR1: 70%, confidence 0.9"},
        {"owner": "Bob", "text": "KR2: 30%, confidence 0.4"},
        {"owner": "Carol", "text": "KR3: 10%, confidence 0.7"},
    ]
    res = handle_tool("compute_checkin_deltas", {"previous": prev, "current": curr})["result"]
    assert res["slipping_count"] == 1
    status_map = {d["kr_id"]: d["status"] for d in res["deltas"]}
    assert status_map["KR1"] == "accelerating"
    assert status_map["KR2"] == "slipping"
    assert status_map["KR3"] == "new"


def test_rollup_rag_health() -> None:
    updates = [
        {"owner": "Alice", "text": "KR1: 75%, confidence 0.85. No blockers."},
        {"owner": "Bob", "text": "KR2: 50%, confidence 0.6. Blocked by review."},
        {"owner": "Carol", "text": "KR3: 15%, confidence 0.3. Blocked by vendor API."},
    ]
    res = handle_tool("rollup_rag_health", {"updates": updates})["result"]
    assert res["rag_counts"] == {"green": 1, "yellow": 1, "red": 1}
    assert res["at_risk_krs"] == ["KR3"]
    assert res["overall_rag"] == "red"


def test_render_okr_report_formats() -> None:
    updates = [
        {"owner": "Alice", "text": "KR1: 80% (+10%), confidence 0.85."},
        {"owner": "Bob", "text": "KR2: 20%, confidence 0.3. Blocked by schema freeze."},
    ]
    md = handle_tool("render_okr_report", {"updates": updates, "format": "markdown"})
    assert md["ok"] is True
    assert "# Weekly OKR Check-in Rollup" in md["result"]["markdown"]
    assert "## Blockers" in md["result"]["markdown"]

    js = handle_tool("render_okr_report", {"updates": updates, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_confidence_percentage_parsing() -> None:
    res = handle_tool("parse_checkin_entries", {"updates": ["KR1: 55%, confidence 80%"]})["result"]
    entry = res["entries"][0]
    assert entry["confidence"] == 0.8
    assert entry["progress_pct"] == 55.0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("parse_checkin_entries", {"updates": []})["ok"] is False
    assert handle_tool("render_okr_report", {"updates": ["KR1: 50%"], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "rollup_rag_health", "--args", json.dumps({"updates": ["KR1: 90%, confidence 0.9"]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["overall_rag"] == "green"
