"""Tests for role-access-review plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import role_access_review as mod


def _grants() -> list[dict]:
    return [
        {"grant_id": "G1", "user": "alice", "app": "prod-db", "role": "admin", "last_used_days": 120, "justification": "oncall"},
        {"grant_id": "G2", "user": "bob", "app": "ci", "role": "viewer", "last_used_days": 5, "active_employee": False},
        {"grant_id": "G3", "user": "carol", "app": "erp", "role": "approver", "last_used_days": 2, "justification": "finance"},
        {"grant_id": "G4", "user": "carol", "app": "erp", "role": "requester", "last_used_days": 1, "justification": "finance"},
        {"grant_id": "G5", "user": "dan", "app": "docs", "role": "editor", "last_used_days": 3, "justification": "team"},
    ]


def _attestations() -> list[dict]:
    return [
        {"grant_id": "G1", "app": "prod-db", "reviewer": "mgr1", "decision": "revoked"},
        {"grant_id": "G2", "app": "ci", "reviewer": "mgr1", "decision": "approved"},
        {"grant_id": "G3", "app": "erp", "reviewer": "mgr2", "decision": "pending"},
        {"grant_id": "G4", "app": "erp", "reviewer": "mgr2", "decision": "pending"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-role-access-review"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_flag_risky_grants_and_sod() -> None:
    res = mod.flag_risky_grants(_grants(), stale_days=90, sod_pairs=[["approver", "requester"]])
    by_id = {g["grant_id"]: g for g in res["grants"]}
    assert by_id["G1"]["risk_level"] == "high"
    assert by_id["G2"]["risk_level"] == "high"
    assert by_id["G3"]["risk_level"] == "high"
    assert any(f.startswith("sod_conflict") for f in by_id["G3"]["flags"])
    assert by_id["G5"]["risk_level"] == "low"


def test_assign_reviewers_no_self_review() -> None:
    reviewers = [{"name": "alice", "apps": ["prod-db"]}, {"name": "mgr2", "apps": ["ci"]}]
    res = mod.assign_reviewers(_grants()[:2], reviewers)
    by_id = {a["grant_id"]: a["reviewer"] for a in res["assignments"]}
    assert by_id["G1"] == "mgr2"
    assert by_id["G2"] == "mgr2"


def test_track_campaign_sla() -> None:
    overdue = mod.track_campaign_sla(_attestations(), current_day=20, due_day=14)
    assert overdue["counts"]["overdue"] == 2
    assert overdue["overdue_reviewers"] == ["mgr2"]

    soon = mod.track_campaign_sla(_attestations(), current_day=12, due_day=14, warn_days=3)
    assert soon["counts"]["due_soon"] == 2


def test_compute_completion_dashboard() -> None:
    dash = mod.compute_completion_dashboard(_attestations())
    assert dash["completion_pct"] == 50.0
    assert dash["revoke_rate_pct"] == 50.0
    assert dash["by_reviewer"]["mgr1"]["done"] == 2


def test_render_review_markdown() -> None:
    md = mod.render_review_markdown(_grants(), attestations=_attestations(), current_day=20, due_day=14, title="Q4 SOC2")
    assert "# Q4 SOC2" in md["content"]
    assert "Completion: 50.0%" in md["content"]
    assert "| G1 |" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("flag_risky_grants", {"grants": []})["ok"] is False
    assert mod.handle_tool("flag_risky_grants", {"grants": _grants(), "stale_days": 0})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_completion_dashboard", "--args", json.dumps({"attestations": _attestations()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["completion_pct"] == 50.0
