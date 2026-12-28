"""Tests for iso27001-gap-map plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-iso27001-gap-map"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/iso27001-gap-map"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_annex_controls_filtering():
    res = handle_tool("list_annex_controls", {"theme": "technological", "core_only": True})
    assert res["ok"] is True
    assert res["result"]["count"] == 5
    assert all(c["theme"] == "technological" and c["core"] for c in res["result"]["controls"])


def test_build_soa_mixed_statuses():
    res = handle_tool(
        "build_soa",
        {
            "themes": ["physical", "people"],
            "entries": [
                {"control_id": "A.7.1", "applicable": False, "justification": "Fully remote org with no owned facilities."},
                {"control_id": "A.7.4", "applicable": False, "justification": "n/a"},
                {"control_id": "A.6.1", "applicable": True, "implemented": True, "evidence": ["hr-doc"]},
                {"control_id": "A.6.3", "applicable": True, "implemented": True, "evidence": []},
            ],
        },
    )
    assert res["ok"] is True
    s = res["result"]["summary"]
    assert s["excluded"] == 2
    assert s["invalid_exclusions"] == 1
    assert s["implemented_with_evidence"] == 1
    assert s["missing_evidence"] == 1
    assert s["not_implemented"] == 1


def test_audit_exclusions_catches_core_and_short():
    res = handle_tool(
        "audit_exclusions",
        {
            "entries": [
                {"control_id": "A.8.5", "applicable": False, "justification": "Not needed."},
                {"control_id": "A.7.1", "applicable": False, "justification": "Remote company without physical offices."},
            ]
        },
    )
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    assert res["result"]["issue_count"] == 2


def test_compute_isms_readiness_full_people():
    entries = [
        {"control_id": "A.6.1", "applicable": True, "implemented": True, "evidence": ["ev1"]},
        {"control_id": "A.6.3", "applicable": True, "implemented": True, "evidence": ["ev2"]},
        {"control_id": "A.6.5", "applicable": True, "implemented": True, "evidence": ["ev3"]},
    ]
    res = handle_tool("compute_isms_readiness", {"themes": ["people"], "entries": entries})
    assert res["ok"] is True
    assert res["result"]["overall_score"] == 100.0
    assert res["result"]["certification_ready"] is True


def test_compute_isms_readiness_empty():
    res = handle_tool("compute_isms_readiness", {"entries": []})
    assert res["result"]["overall_score"] == 0.0
    assert res["result"]["grade"] == "F"


def test_render_soa_markdown():
    res = handle_tool("render_soa_markdown", {"themes": ["physical"], "entries": []})
    assert res["ok"] is True
    assert "| Control | Theme |" in res["result"]["markdown"]
    assert "A.7.1" in res["result"]["markdown"]


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_annex_controls", {"theme": "invalid"})["ok"] is False
    assert handle_tool("build_soa", {"entries": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_annex_controls", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_annex_controls", "--args", '{"theme":"physical"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 2
