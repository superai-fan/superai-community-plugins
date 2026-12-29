"""Tests for zero-trust-mesh."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-zero-trust-mesh"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: zero-trust-mesh" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_mesh_identity() -> None:
    good = handle_tool("audit_mesh_identity", {
        "mtls_mode": "strict",
        "workload_identity_spiffe": True,
        "cert_ttl_hours": 24,
        "default_deny_authz": True,
        "egress_controlled": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_mesh_identity", {"mtls_mode": "disable", "workload_identity_spiffe": False, "cert_ttl_hours": 500, "default_deny_authz": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 4


def test_audit_mesh_resilience() -> None:
    good = handle_tool("audit_mesh_resilience", {
        "timeout_ms": 2000,
        "max_retries": 2,
        "retry_idempotent_only": True,
        "outlier_ejection": True,
        "circuit_breaker": True,
        "traffic_splits": [{"subset": "v1", "weight": 90}, {"subset": "v2", "weight": 10}],
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_mesh_resilience", {
        "timeout_ms": 0,
        "max_retries": 2,
        "retry_idempotent_only": False,
        "traffic_splits": [{"subset": "v1", "weight": 70}, {"subset": "v2", "weight": 20}],
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_estimate_sidecar_overhead() -> None:
    res = handle_tool("estimate_sidecar_overhead", {"pod_count": 200, "cpu_mcores_per_sidecar": 50, "mem_mb_per_sidecar": 64, "hops_per_call": 4, "p99_overhead_ms_per_hop": 1.5})
    assert res["ok"] is True
    assert res["result"]["total_cpu_cores"] == 10.0
    assert res["result"]["total_memory_gb"] == 12.5
    assert res["result"]["added_p99_latency_ms"] == 6.0


def test_build_checklist_and_render() -> None:
    chk = handle_tool("build_mesh_rollout_checklist", {"ambient_or_sidecar": "sidecar"})
    assert chk["ok"] is True and chk["result"]["total_items"] == 6

    rep = handle_tool("render_mesh_review", {
        "mesh_name": "prod-istio",
        "identity": {"mtls_mode": "strict", "workload_identity_spiffe": True, "cert_ttl_hours": 12, "default_deny_authz": True, "egress_controlled": True},
        "resilience": {"timeout_ms": 1500, "max_retries": 1, "retry_idempotent_only": True, "outlier_ejection": True, "circuit_breaker": True},
        "overhead": {"pod_count": 100},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_mesh_identity", {"mtls_mode": "bogus"})["ok"] is False
    assert handle_tool("estimate_sidecar_overhead", {"pod_count": 0})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "estimate_sidecar_overhead", "--args", json.dumps({"pod_count": 50})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_cpu_cores"] == 2.5
    assert main(["--tool", "estimate_sidecar_overhead", "--args", "{bad"]) == 2


def test_permissive_waiver_is_ready() -> None:
    res = handle_tool("audit_mesh_identity", {
        "mtls_mode": "permissive",
        "legacy_plaintext_waiver": True,
        "workload_identity_spiffe": True,
        "cert_ttl_hours": 24,
        "default_deny_authz": True,
        "egress_controlled": True,
    })
    assert res["ok"] is True and res["result"]["status"] == "READY"
