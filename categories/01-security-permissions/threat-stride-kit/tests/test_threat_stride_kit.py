"""Tests for threat-stride-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import threat_stride_kit as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sample_arch() -> tuple[list[dict], list[dict]]:
    components = [
        {"id": "user", "name": "Browser User", "type": "actor", "boundary": "internet"},
        {"id": "api", "name": "Payment API", "type": "process", "boundary": "dmz", "sensitivity": "pii"},
        {"id": "db", "name": "Orders DB", "type": "store", "boundary": "internal", "sensitivity": "confidential", "encrypted": False},
        {"id": "orphan", "name": "Unused Worker", "type": "process", "boundary": "internal"},
    ]
    flows = [
        {"from": "user", "to": "api", "data": "checkout request", "encrypted": False, "authenticated": False, "audited": False, "sensitivity": "pii"},
        {"from": "api", "to": "db", "data": "order record", "encrypted": True, "authenticated": True, "audited": True, "sensitivity": "confidential"},
    ]
    return components, flows


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-threat-stride-kit"
    assert manifest["slug"] == "threat-stride-kit"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_score_dread_bands() -> None:
    crit = mod.score_dread(9, 9, 8, 9, 8)
    assert crit["severity"] == "critical"
    assert crit["average"] == 8.6

    high = mod.score_dread(7, 7, 7, 6, 7)
    assert high["severity"] == "high"

    low = mod.score_dread(2, 2, 2, 3, 2)
    assert low["severity"] == "low"


def test_analyze_trust_boundaries() -> None:
    comps, flows = _sample_arch()
    tb = mod.analyze_trust_boundaries(comps, flows)
    assert tb["boundary_count"] == 3
    assert tb["crossing_count"] == 2
    assert tb["isolated_components"] == ["orphan"]
    first = tb["crossings"][0]
    assert set(first["missing_controls"]) == {"encryption", "authentication", "audit_logging"}


def test_build_threat_model_enumerates_stride() -> None:
    comps, flows = _sample_arch()
    model = mod.build_threat_model(comps, flows, system_name="Checkout")
    assert model["system_name"] == "Checkout"
    assert model["threat_count"] >= 15
    expected_cats = {"Spoofing", "Tampering", "Repudiation", "Information Disclosure", "Denial of Service", "Elevation of Privilege"}
    assert expected_cats <= set(model["stride_counts"].keys())
    assert model["mitigation_plan"]
    # Sorted descending by DREAD score
    scores = [t["dread_score"] for t in model["threats"]]
    assert scores == sorted(scores, reverse=True)


def test_encrypted_store_skips_rest_disclosure() -> None:
    comps = [{"id": "s1", "name": "Vault", "type": "store", "boundary": "internal", "encrypted": True}]
    model = mod.build_threat_model(comps, flows=[])
    assert not any(t["category"] == "Information Disclosure" for t in model["threats"])


def test_prioritize_mitigations_deduplicates() -> None:
    threats = [
        {"id": "T1", "category": "Tampering", "mitigation": "Enforce TLS", "dread_score": 8.0},
        {"id": "T2", "category": "Information Disclosure", "mitigation": "Enforce TLS", "dread_score": 7.5},
        {"id": "T3", "category": "Denial of Service", "mitigation": "Rate limit", "dread_score": 6.0},
    ]
    res = mod.prioritize_mitigations(threats)
    assert res["count"] == 2
    assert res["mitigations"][0]["mitigation"] == "Enforce TLS"
    assert res["mitigations"][0]["covers_count"] == 2


def test_render_markdown_report() -> None:
    comps, flows = _sample_arch()
    out = mod.handle_tool("render_markdown_report", {"system_name": "Checkout", "components": comps, "flows": flows})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    md = out["result"]["markdown"]
    assert "# STRIDE Threat Model: Checkout" in md
    assert "## Severity Summary" in md
    assert "## Prioritized Mitigations" in md


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_threat_model", {"components": []})["ok"] is False
    assert mod.handle_tool("score_dread", {"damage": 11, "reproducibility": 5, "exploitability": 5, "affected_users": 5, "discoverability": 5})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_dread", "--args", json.dumps({"damage": 8, "reproducibility": 8, "exploitability": 7, "affected_users": 9, "discoverability": 8})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["severity"] == "critical"
    assert mod.main(["--tool", "score_dread", "--args", "{bad"]) == 2
