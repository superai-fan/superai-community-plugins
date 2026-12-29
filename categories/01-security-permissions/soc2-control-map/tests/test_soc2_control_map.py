"""Tests for soc2-control-map plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-soc2-control-map"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/soc2-control-map"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_criteria_filtering():
    res = handle_tool("list_criteria", {"category": "availability"})
    assert res["ok"] is True
    assert res["result"]["count"] == 2
    assert all(c["category"] == "availability" for c in res["result"]["criteria"])


def test_map_evidence_statuses_and_orphans():
    res = handle_tool(
        "map_evidence",
        {
            "as_of": "2026-06-01",
            "categories": ["availability", "confidentiality"],
            "evidence": [
                {"id": "e1", "control_id": "A1.1", "reviewed_at": "2026-05-20", "samples": 4},
                {"id": "e2", "control_id": "A1.2", "reviewed_at": "2025-01-01", "samples": 1},
                {"id": "e3", "control_id": "C1.1", "reviewed_at": "2026-05-10", "samples": 1},
                {"id": "e4", "control_id": "UNKNOWN-99", "reviewed_at": "2026-05-10"},
            ],
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["status_counts"] == {"satisfied": 1, "partial": 1, "stale": 1, "missing": 1}
    assert d["orphan_evidence_ids"] == ["e4"]


def test_detect_stale_evidence():
    res = handle_tool(
        "detect_stale_evidence",
        {
            "as_of": "2026-06-01",
            "evidence": [
                {"id": "fresh", "control_id": "CC6.1", "reviewed_at": "2026-05-01"},
                {"id": "old", "control_id": "CC6.1", "reviewed_at": "2025-12-01"},
                {"id": "nodate", "control_id": "CC6.1"},
            ],
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["fresh_count"] == 1
    assert d["stale_count"] == 2
    assert d["unknown_date_count"] == 1


def test_compute_readiness_score_full():
    res = handle_tool(
        "compute_readiness_score",
        {
            "as_of": "2026-06-01",
            "categories": ["availability"],
            "evidence": [
                {"id": "e1", "control_id": "A1.1", "reviewed_at": "2026-05-20", "samples": 4},
                {"id": "e2", "control_id": "A1.2", "reviewed_at": "2026-05-20", "samples": 1},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["overall_score"] == 100.0
    assert res["result"]["audit_ready"] is True
    assert res["result"]["grade"] == "A"


def test_generate_gap_checklist_priority():
    res = handle_tool(
        "generate_gap_checklist",
        {
            "as_of": "2026-06-01",
            "categories": ["availability", "confidentiality"],
            "evidence": [{"id": "e1", "control_id": "A1.1", "reviewed_at": "2026-05-20", "samples": 2}],
        },
    )
    assert res["ok"] is True
    cl = res["result"]["checklist"]
    assert cl[0]["status"] == "missing"
    assert cl[-1]["status"] == "partial"


def test_compute_readiness_score_empty_evidence():
    res = handle_tool("compute_readiness_score", {"as_of": "2026-06-01", "evidence": []})
    assert res["result"]["overall_score"] == 0.0
    assert res["result"]["audit_ready"] is False


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_criteria", {"category": "invalid"})["ok"] is False
    assert handle_tool("map_evidence", {"evidence": [], "as_of": "bad-date"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_criteria", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_criteria", "--args", '{"category":"privacy"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 2
