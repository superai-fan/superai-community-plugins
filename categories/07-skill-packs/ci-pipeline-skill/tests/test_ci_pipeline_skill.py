"""Tests for ci-pipeline-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-ci-pipeline-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: ci-pipeline-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_ci_speed() -> None:
    good = handle_tool("audit_ci_speed", {"pr_p95_minutes": 10, "target_p95_minutes": 15, "dep_caching_enabled": True, "test_sharding_enabled": True, "parallel_jobs": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_ci_speed", {"pr_p95_minutes": 30, "target_p95_minutes": 15})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_hermeticity_signing() -> None:
    good = handle_tool("audit_hermeticity_signing", {"deps_pinned": True, "actions_sha_pinned": True, "ephemeral_runners": True, "least_priv_tokens": True, "artifacts_signed": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_hermeticity_signing", {"deps_pinned": False, "least_priv_tokens": False, "artifacts_signed": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_flake_quarantine() -> None:
    good = handle_tool("audit_flake_quarantine", {"flake_rate_pct": 0.5, "quarantine_lane_enabled": True, "owner_ticket_created": True, "max_auto_retries": 1})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_flake_quarantine", {"flake_rate_pct": 5.0, "max_flake_rate_pct": 1.5})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_deploy_gates() -> None:
    good = handle_tool("audit_deploy_gates", {"required_status_checks": True, "protected_prod_env": True, "canary_or_progressive": True, "post_deploy_smoke_tests": True, "automated_rollback": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_deploy_gates", {"required_status_checks": False, "protected_prod_env": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_render_ci_review() -> None:
    rep = handle_tool("render_ci_review", {
        "pipeline_name": "core-ci",
        "speed": {"pr_p95_minutes": 9, "dep_caching_enabled": True, "test_sharding_enabled": True, "parallel_jobs": True},
        "supply_chain": {"deps_pinned": True, "actions_sha_pinned": True, "ephemeral_runners": True, "least_priv_tokens": True, "artifacts_signed": True},
        "flakes": {"flake_rate_pct": 0.4, "quarantine_lane_enabled": True, "owner_ticket_created": True},
        "gates": {"required_status_checks": True, "protected_prod_env": True, "canary_or_progressive": True, "post_deploy_smoke_tests": True, "automated_rollback": True},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_ci_speed", {"pr_p95_minutes": -1})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"flake_rate_pct": 0.3, "quarantine_lane_enabled": True, "owner_ticket_created": True})
    assert main(["--tool", "audit_flake_quarantine", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "audit_flake_quarantine", "--args", "{bad"]) == 2
