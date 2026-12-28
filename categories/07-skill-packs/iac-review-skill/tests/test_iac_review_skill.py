"""Tests for iac-review-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import iac_review_skill as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def _clean_plan() -> dict:
    return {
        "environment": "prod",
        "adds": 2,
        "changes": 1,
        "destroys": 0,
        "replaces": 0,
        "modules": [{"name": "vpc", "ref": "v5.1.0"}, {"name": "app", "ref": "sha256:abcdef0123456789"}],
        "encrypted_storage": True,
        "backup_enabled": True,
        "tags_complete": True,
        "rollback_documented": True,
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-iac-review-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: iac-review-skill" in skill
    assert "state drift" in skill.lower() and "rollback" in skill.lower()


def test_audit_module_pins() -> None:
    ok = mod.audit_module_pins([{"name": "vpc", "ref": "1.2.3"}, {"name": "img", "ref": "sha256:1234567890abcdef"}])
    assert ok["all_pinned"] is True

    bad = mod.audit_module_pins([{"name": "db", "ref": "main"}, {"name": "api", "ref": "latest"}])
    assert bad["all_pinned"] is False
    assert len(bad["unpinned"]) == 2


def test_compute_iac_blast_radius() -> None:
    low = mod.compute_iac_blast_radius("dev", adds=2)
    assert low["blast_radius_level"] == "contained"

    crit = mod.compute_iac_blast_radius("prod", destroys=2, replaces=1)
    assert crit["blast_radius_level"] == "critical"


def test_audit_iac_plan_approved_and_blocked() -> None:
    ok = mod.audit_iac_plan(_clean_plan())
    assert ok["decision"] == "approved"
    assert ok["score"] == 100

    bad = mod.audit_iac_plan({"environment": "prod", "destroys": 1, "has_state_drift": True, "modules": [{"name": "m", "ref": "main"}]})
    assert bad["decision"] == "blocked"
    rules = {i["rule"] for i in bad["issues"]}
    assert "unresolved_state_drift" in rules
    assert "unapproved_prod_destroy_or_replace" in rules


def test_build_iac_checklist() -> None:
    dev = mod.build_iac_checklist("dev")
    prod = mod.build_iac_checklist("prod")
    assert prod["count"] > dev["count"]


def test_render_iac_signoff_envelope() -> None:
    out = mod.handle_tool("render_iac_signoff", {"title": "Add payments subnet", "plan": _clean_plan()})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_iac_signoff"
    assert "# IaC PR Review: Add payments subnet" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_iac_checklist", {"environment": "qa"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_iac_blast_radius", "--args", json.dumps({"environment": "staging", "changes": 2})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["environment"] == "staging"
