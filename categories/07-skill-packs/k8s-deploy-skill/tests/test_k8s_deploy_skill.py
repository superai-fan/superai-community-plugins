"""Tests for k8s-deploy-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import k8s_deploy_skill as mod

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


def _good_spec() -> dict:
    return {
        "name": "orders-api",
        "image": "registry.example.com/orders:1.2.3",
        "replicas": 3,
        "has_readiness_probe": True,
        "has_liveness_probe": True,
        "cpu_reservation": "250m",
        "memory_reservation": "256Mi",
        "memory_limit": "512Mi",
        "has_pdb": True,
        "has_hpa": True,
        "has_topology_spread": True,
    }


def _good_sc() -> dict:
    return {
        "privileged": False,
        "runAsNonRoot": True,
        "allowPrivilegeEscalation": False,
        "readOnlyRootFilesystem": True,
        "drop_all_caps": True,
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-k8s-deploy-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: k8s-deploy-skill" in skill
    assert "PDB" in skill and "securityContext" in skill


def test_audit_deployment_clean_and_gaps() -> None:
    ok = mod.audit_deployment(_good_spec())
    assert ok["score"] == 100
    assert ok["findings"] == []

    bad = mod.audit_deployment({"name": "legacy", "image": "app:latest", "replicas": 1})
    rules = {f["rule"] for f in bad["findings"]}
    assert "unpinned_image_tag" in rules
    assert "missing_readiness_probe" in rules
    assert "missing_pdb" in rules


def test_audit_security_context() -> None:
    ok = mod.audit_security_context(_good_sc())
    assert ok["hardened"] is True
    assert ok["score"] == 100

    bad = mod.audit_security_context({"privileged": True})
    assert bad["hardened"] is False
    assert bad["error_count"] >= 3


def test_build_k8s_checklist_scales() -> None:
    t0 = mod.build_k8s_checklist("tier0")
    t3 = mod.build_k8s_checklist("tier3")
    assert t0["count"] > t3["count"]


def test_score_readiness_verdicts() -> None:
    app = mod.score_readiness(_good_spec(), _good_sc())
    assert app["verdict"] == "approved"
    assert app["score"] == 100

    blk = mod.score_readiness({"name": "x", "image": "app:1"}, {"privileged": True})
    assert blk["verdict"] == "blocked"


def test_render_signoff_report_envelope() -> None:
    out = mod.handle_tool("render_signoff_report", {"spec": _good_spec(), "security_context": _good_sc()})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_signoff_report"
    assert "# K8s Pre-Prod Readiness Report: `orders-api`" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_k8s_checklist", {"tier": "tier9"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_k8s_checklist", "--args", json.dumps({"tier": "tier1"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["tier"] == "tier1"
