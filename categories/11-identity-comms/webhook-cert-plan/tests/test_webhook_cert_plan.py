"""Tests for webhook-cert-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_cert_plan as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-cert-plan"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_audit_cert_expiries_bands() -> None:
    certs = [
        {"id": "expired", "not_after": "2026-12-01T00:00:00Z"},
        {"id": "crit", "not_after": "2026-12-30T00:00:00Z"},
        {"id": "warn", "not_after": "2027-01-15T00:00:00Z"},
        {"id": "ok", "not_after": "2027-06-01T00:00:00Z"},
    ]
    res = mod.audit_cert_expiries(certs, now_iso="2026-12-26T00:00:00Z", warn_days=30, critical_days=7)
    assert res["counts"]["expired"] == 1
    assert res["counts"]["critical"] == 1
    assert res["counts"]["warning"] == 1
    assert res["counts"]["healthy"] == 1


def test_validate_dual_cert_overlap_valid_and_short() -> None:
    old_c = {"ca_id": "ca-1", "sans": ["wh.example.com"], "not_before": "2026-01-01T00:00:00Z", "not_after": "2027-01-20T00:00:00Z"}
    new_c = {"ca_id": "ca-1", "sans": ["wh.example.com"], "not_before": "2027-01-01T00:00:00Z", "not_after": "2028-01-01T00:00:00Z"}
    ok = mod.validate_dual_cert_overlap(old_c, new_c, min_overlap_days=7)
    assert ok["valid_overlap"] is True
    assert ok["overlap_days"] == 19.0

    bad_c = {"ca_id": "ca-2", "sans": ["other.example.com"], "not_before": "2027-01-18T00:00:00Z", "not_after": "2028-01-01T00:00:00Z"}
    bad = mod.validate_dual_cert_overlap(old_c, bad_c, min_overlap_days=7)
    assert bad["valid_overlap"] is False
    assert len(bad["issues"]) == 3


def test_detect_chain_mismatches_wildcard() -> None:
    cert = {"ca_id": "ca-prod", "sans": ["*.example.com"]}
    assert mod.detect_chain_mismatches(cert, ["ca-prod"], expected_san="hooks.example.com")["valid"] is True
    assert mod.detect_chain_mismatches(cert, ["ca-other"], expected_san="hooks.example.com")["ca_trusted"] is False
    assert mod.detect_chain_mismatches(cert, ["ca-prod"], expected_san="a.b.example.com")["san_matched"] is False


def test_plan_rollover_schedule() -> None:
    plan = mod.plan_rollover_schedule("wh-1", "2027-03-01T00:00:00Z", lead_days=30, overlap_days=14)
    assert len(plan["milestones"]) == 5
    assert plan["milestones"][0]["phase"] == "issue_new"
    assert plan["milestones"][-1]["phase"] == "retire_old"


def test_render_rotation_markdown() -> None:
    md = mod.render_rotation_markdown("wh-1", "2027-03-01T00:00:00Z")
    assert "# Certificate Rollover Plan: `wh-1`" in md["content"]
    assert "| `cutover_primary` |" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("plan_rollover_schedule", {"cert_id": "x", "old_not_after": "2027-03-01T00:00:00Z", "lead_days": 10, "overlap_days": 12})["ok"] is False
    assert mod.handle_tool("audit_cert_expiries", {"certs": [], "warn_days": 5, "critical_days": 10})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"cert_id": "wh-1", "old_not_after": "2027-03-01T00:00:00Z"})
    assert mod.main(["--tool", "plan_rollover_schedule", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert len(out["result"]["milestones"]) == 5
