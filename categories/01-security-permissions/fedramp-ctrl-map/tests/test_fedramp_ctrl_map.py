"""Tests for fedramp-ctrl-map plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-fedramp-ctrl-map"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/fedramp-ctrl-map"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_baseline_controls_growth():
    low = handle_tool("list_baseline_controls", {"impact_level": "low"})["result"]["count"]
    mod = handle_tool("list_baseline_controls", {"impact_level": "moderate"})["result"]["count"]
    high = handle_tool("list_baseline_controls", {"impact_level": "high"})["result"]["count"]
    assert low < mod < high


def test_map_ssp_controls_demotes_missing_evidence():
    res = handle_tool(
        "map_ssp_controls",
        {
            "impact_level": "low",
            "controls": [
                {"id": "AC-2", "status": "implemented", "evidence": ["ev-ac2"]},
                {"id": "AC-3", "status": "implemented", "evidence": []},
                {"id": "AU-2", "status": "inherited"},
            ],
        },
    )
    assert res["ok"] is True
    c = res["result"]["status_counts"]
    assert c["implemented"] == 1
    assert c["planned"] == 1
    assert c["inherited"] == 1


def test_evaluate_poam_slas():
    res = handle_tool(
        "evaluate_poam_slas",
        {
            "as_of": "2026-03-01",
            "items": [
                {"id": "P1", "control_id": "SI-2", "severity": "high", "detected_at": "2026-01-01", "status": "open"},
                {"id": "P2", "control_id": "CM-2", "severity": "low", "detected_at": "2026-02-01", "status": "open"},
                {"id": "P3", "control_id": "RA-5", "severity": "high", "detected_at": "2026-01-01", "status": "open", "deviation_approved": True},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["overdue_count"] == 1
    assert res["result"]["overdue_high_count"] == 1


def test_compute_ato_readiness_full_and_penalized():
    low_ctrls = handle_tool("list_baseline_controls", {"impact_level": "low"})["result"]["controls"]
    full = [{"id": c["id"], "status": "implemented", "evidence": ["ssp-ev"]} for c in low_ctrls]
    ok = handle_tool("compute_ato_readiness", {"impact_level": "low", "controls": full, "as_of": "2026-03-01"})
    assert ok["result"]["ato_readiness_score"] == 100.0
    assert ok["result"]["ato_ready"] is True

    pen = handle_tool(
        "compute_ato_readiness",
        {
            "impact_level": "low",
            "controls": full,
            "as_of": "2026-03-01",
            "poam_items": [{"id": "P1", "severity": "high", "detected_at": "2026-01-01", "status": "open"}],
        },
    )
    assert pen["result"]["ato_ready"] is False
    assert pen["result"]["poam_penalty"] == 12.0


def test_render_ssp_summary():
    res = handle_tool("render_ssp_summary", {"impact_level": "low", "controls": [{"id": "AC-2", "status": "inherited"}]})
    assert res["ok"] is True
    assert "| Family | Ready | Total |" in res["result"]["markdown"]


def test_list_baseline_controls_family_filter():
    res = handle_tool("list_baseline_controls", {"impact_level": "high", "family": "AC"})
    assert res["result"]["count"] == 4


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_baseline_controls", {"impact_level": "extreme"})["ok"] is False
    assert handle_tool("evaluate_poam_slas", {"items": [{"id": "x", "detected_at": "bad"}]})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_baseline_controls", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_baseline_controls", "--args", '{"impact_level":"low"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["impact_level"] == "low"
