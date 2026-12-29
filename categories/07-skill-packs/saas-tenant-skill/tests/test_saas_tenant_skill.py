"""Tests for saas-tenant-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-saas-tenant-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: saas-tenant-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_isolation_model() -> None:
    good = handle_tool("audit_isolation_model", {
        "model": "pool",
        "rls_enabled": True,
        "cache_key_tenant_scoped": True,
        "queue_tenant_scoped": True,
        "cross_tenant_tests_in_ci": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_isolation_model", {
        "model": "pool",
        "rls_enabled": False,
        "cache_key_tenant_scoped": False,
        "cross_tenant_tests_in_ci": False,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_noisy_neighbor_quotas() -> None:
    good = handle_tool("audit_noisy_neighbor_quotas", {
        "per_tenant_rate_limit": True,
        "per_tenant_concurrency_cap": True,
        "per_tenant_storage_quota": True,
        "fair_queue_scheduling": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_noisy_neighbor_quotas", {"per_tenant_rate_limit": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_tenant_lifecycle() -> None:
    good = handle_tool("audit_tenant_lifecycle", {
        "automated_onboarding": True,
        "export_supported": True,
        "single_tenant_restore": True,
        "deletion_sla_days": 14,
        "delete_drill_verified": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_tenant_lifecycle", {"export_supported": False, "deletion_sla_days": 60})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_build_tenant_checklist() -> None:
    pool = handle_tool("build_tenant_checklist", {"model": "pool"})
    silo = handle_tool("build_tenant_checklist", {"model": "silo"})
    assert pool["ok"] is True and any("RLS" in i["item"] for i in pool["result"]["items"])
    assert silo["ok"] is True and any("KMS" in i["item"] for i in silo["result"]["items"])


def test_render_tenant_review() -> None:
    rep = handle_tool("render_tenant_review", {
        "platform_name": "AcmeSaaS",
        "isolation": {"model": "bridge", "cache_key_tenant_scoped": True, "queue_tenant_scoped": True, "cross_tenant_tests_in_ci": True},
        "quotas": {"per_tenant_rate_limit": True, "per_tenant_concurrency_cap": True, "per_tenant_storage_quota": True, "fair_queue_scheduling": True},
        "lifecycle": {"automated_onboarding": True, "export_supported": True, "single_tenant_restore": True, "deletion_sla_days": 15, "delete_drill_verified": True},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_isolation_model", {"model": "hybrid"})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "build_tenant_checklist", "--args", json.dumps({"model": "pool"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_items"] == 6
    assert main(["--tool", "build_tenant_checklist", "--args", "{bad"]) == 2
