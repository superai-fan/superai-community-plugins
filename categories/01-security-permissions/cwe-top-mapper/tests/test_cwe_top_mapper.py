"""Tests for cwe-top-mapper plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cwe_top_mapper as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cwe-top-mapper"
    assert manifest["slug"] == "cwe-top-mapper"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_lookup_cwe_known_and_unknown() -> None:
    known = mod.lookup_cwe("cwe-89")
    assert known["known"] is True
    assert known["pillar"] == "Injection"
    assert known["severity"] == "critical"

    unk = mod.lookup_cwe("9999")
    assert unk["known"] is False
    assert unk["cwe_id"] == "CWE-9999"


def test_deduplicate_findings() -> None:
    raw = [
        {"id": "1", "file": "app/db.py", "line": 42, "cwe": "CWE-89", "severity": "high", "scanner": "tool-a"},
        {"id": "2", "file": "app/db.py", "line": 42, "cwe": "89", "severity": "critical", "scanner": "tool-b"},
        {"id": "3", "file": "app/web.py", "line": 10, "cwe": "CWE-79", "severity": "high", "scanner": "tool-a"},
    ]
    res = mod.deduplicate_findings(raw)
    assert res["unique_count"] == 2
    assert res["duplicates_removed"] == 1
    assert res["findings"][0]["severity"] == "critical"
    assert res["findings"][0]["scanners"] == ["tool-a", "tool-b"]


def test_map_findings_to_cwe_pillars() -> None:
    raw = [
        {"file": "a.py", "line": 1, "cwe": "CWE-89"},
        {"file": "b.py", "line": 2, "cwe": "CWE-79"},
        {"file": "c.py", "line": 3, "cwe": "CWE-918"},
    ]
    res = mod.map_findings_to_cwe(raw)
    assert res["unique_findings"] == 3
    assert res["pillars"][0]["pillar"] == "Injection"
    assert res["pillars"][0]["count"] == 2


def test_compute_burndown() -> None:
    raw = [
        {"id": "f1", "file": "a.py", "line": 1, "cwe": "CWE-89", "effort_hours": 4},
        {"id": "f2", "file": "b.py", "line": 2, "cwe": "CWE-287", "effort_hours": 8},
        {"id": "f3", "file": "c.py", "line": 3, "cwe": "CWE-1333", "effort_hours": 2},
    ]
    burn = mod.compute_burndown(raw, sprint_capacity_hours=8)
    assert burn["sprints_required"] == 2
    assert burn["sprints"][-1]["remaining_risk"] == 0


def test_render_cwe_summary() -> None:
    out = mod.handle_tool("render_cwe_summary", {
        "title": "AppSec Q2",
        "findings": [{"file": "a.py", "line": 1, "cwe": "CWE-798"}],
    })
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "# AppSec Q2" in out["result"]["markdown"]
    assert "## CWE Pillars" in out["result"]["markdown"]


def test_empty_findings_handled() -> None:
    assert mod.map_findings_to_cwe([])["unique_findings"] == 0
    assert mod.compute_burndown([])["sprints_required"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("lookup_cwe", {"cwe_id": "invalid"})["ok"] is False
    assert mod.handle_tool("compute_burndown", {"findings": [], "sprint_capacity_hours": 0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "lookup_cwe", "--args", json.dumps({"cwe_id": "CWE-918"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["pillar"] == "Request Forgery"
    assert mod.main(["--tool", "lookup_cwe", "--args", "{bad"]) == 2
