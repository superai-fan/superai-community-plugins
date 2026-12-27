"""Tests for compliance-soc-kit."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-compliance-soc-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: compliance-soc-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_scope_and_owners() -> None:
    good = handle_tool("audit_scope_and_owners", {
        "system_inventory_complete": True,
        "subprocessors_listed": True,
        "observation_window_defined": True,
        "controls_with_owners_pct": 100.0,
        "management_assertion_drafted": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_scope_and_owners", {"system_inventory_complete": False, "observation_window_defined": False, "controls_with_owners_pct": 80.0})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_evidence_automation() -> None:
    good = handle_tool("audit_evidence_automation", {
        "controls": [
            {"id": "CC6.1", "automated": True, "fresh": True, "timestamped": True},
            {"id": "CC7.2", "automated": True, "fresh": True, "timestamped": True},
        ]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["automation_pct"] == 100.0

    bad = handle_tool("audit_evidence_automation", {"controls": [{"id": "CC6.2", "automated": False, "fresh": False, "timestamped": False}]})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_exceptions_waivers() -> None:
    good = handle_tool("audit_exceptions_waivers", {
        "exceptions": [{"id": "EX-1", "approved": True, "compensating_control": "MFA + bastion", "expired": False, "has_expiry_date": True}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_exceptions_waivers", {"exceptions": [{"id": "EX-2", "approved": False, "expired": True}]})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_build_walkthrough_prep() -> None:
    soc = handle_tool("build_walkthrough_prep", {"framework": "soc2_type2"})
    iso = handle_tool("build_walkthrough_prep", {"framework": "iso27001"})
    assert soc["ok"] is True and any("CUEC" in i["item"] for i in soc["result"]["items"])
    assert iso["ok"] is True and any("SoA" in i["item"] for i in iso["result"]["items"])


def test_render_compliance_review() -> None:
    rep = handle_tool("render_compliance_review", {
        "org_name": "AcmeInc",
        "scope": {"system_inventory_complete": True, "subprocessors_listed": True, "observation_window_defined": True, "controls_with_owners_pct": 100, "management_assertion_drafted": True},
        "evidence_controls": [{"id": "C1", "automated": True, "fresh": True, "timestamped": True}],
        "exceptions": [],
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_evidence_automation", {"controls": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "build_walkthrough_prep", "--args", json.dumps({"framework": "iso27001"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_items"] == 5
    assert main(["--tool", "build_walkthrough_prep", "--args", "{bad"]) == 2
