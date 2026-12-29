"""Tests for threat-cvss-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import threat_cvss_calc as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-threat-cvss-calc"
    assert manifest["slug"] == "threat-cvss-calc"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_score_cvss_v31_reference_vectors() -> None:
    crit = mod.score_cvss_v31("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H")
    assert crit["base_score"] == 9.8
    assert crit["base_severity"] == "Critical"

    scoped = mod.score_cvss_v31("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H")
    assert scoped["base_score"] == 10.0

    none_v = mod.score_cvss_v31("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N")
    assert none_v["base_score"] == 0.0
    assert none_v["base_severity"] == "None"

    med = mod.score_cvss_v31("CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N")
    assert med["base_score"] == 6.1
    assert med["base_severity"] == "Medium"


def test_temporal_and_environmental_scores() -> None:
    vec = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H/E:P/RL:O/RC:C/CR:L/IR:L/AR:L"
    res = mod.score_cvss_v31(vec)
    assert res["base_score"] == 9.8
    assert res["temporal_score"] < res["base_score"]
    assert res["environmental_score"] < res["temporal_score"]


def test_parse_cvss_vector_flags() -> None:
    parsed = mod.parse_cvss_vector("CVSS:3.1/AV:L/AC:H/PR:H/UI:R/S:U/C:L/I:N/A:N/E:U")
    assert parsed["version"] == "3.1"
    assert parsed["has_temporal"] is True
    assert parsed["has_environmental"] is False


def test_triage_vuln_epss_tiers() -> None:
    p0 = mod.triage_vuln_epss("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", epss=0.85, kev=True, internet_exposed=True)
    assert p0["priority_tier"] == "P0"
    assert p0["patch_sla_days"] == 2

    p3 = mod.triage_vuln_epss("CVSS:3.1/AV:P/AC:H/PR:H/UI:R/S:U/C:L/I:N/A:N", epss=0.01)
    assert p3["priority_tier"] == "P3"
    assert p3["patch_sla_days"] == 90


def test_batch_triage_vulns_sorted() -> None:
    vulns = [
        {"id": "low", "vector": "CVSS:3.1/AV:P/AC:H/PR:H/UI:R/S:U/C:L/I:N/A:N", "epss": 0.01},
        {"id": "crit", "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H", "epss": 0.92, "kev": True, "internet_exposed": True},
        {"id": "med", "vector": "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:L/I:L/A:N", "epss": 0.25},
    ]
    res = mod.batch_triage_vulns(vulns)
    assert res["total"] == 3
    assert [r["id"] for r in res["ranked"]] == ["crit", "med", "low"]


def test_compare_cvss_vectors() -> None:
    out = mod.handle_tool("compare_cvss_vectors", {
        "before": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "after": "CVSS:3.1/AV:L/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H",
    })
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["risk_direction"] == "decreased"
    assert out["result"]["base_delta"] < 0
    assert len(out["result"]["changed_metrics"]) == 2


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_cvss_vector", {"vector": "BAD"})["ok"] is False
    assert mod.handle_tool("parse_cvss_vector", {"vector": "CVSS:3.1/AV:N"})["ok"] is False
    assert mod.handle_tool("triage_vuln_epss", {"vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", "epss": 2.0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    v_args = json.dumps({"vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"})
    assert mod.main(["--tool", "score_cvss_v31", "--args", v_args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["base_score"] == 9.8
    assert mod.main(["--tool", "score_cvss_v31", "--args", "{bad"]) == 2
