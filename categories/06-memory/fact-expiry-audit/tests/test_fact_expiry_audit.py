"""Tests for fact-expiry-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import fact_expiry_audit as mod

FACTS = [
    {"id": "f1", "text": "Current outage status on gateway", "updated_at": "2026-12-01", "importance": 0.9, "dependents": 3},
    {"id": "f2", "text": "Latest SDK version is 2.4.1", "updated_at": "2026-10-05", "importance": 0.7},
    {"id": "f3", "text": "Retention policy requires quarterly audit", "updated_at": "2026-06-01", "importance": 0.8},
    {"id": "f4", "text": "Water freezes at zero Celsius", "updated_at": "2026-01-01", "importance": 0.4},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-fact-expiry-audit"
    assert manifest["slug"] == "fact-expiry-audit"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_classify_volatility() -> None:
    res = mod.classify_volatility(FACTS)
    assert res["counts_by_class"] == {"ephemeral": 1, "versioned": 1, "policy": 1, "stable": 1}


def test_audit_freshness_statuses() -> None:
    res = mod.audit_freshness(FACTS, as_of="2026-12-26", warn_days=14)
    assert res["status_counts"]["expired"] == 2
    assert res["status_counts"]["expiring_soon"] == 1
    assert res["status_counts"]["fresh"] == 1
    assert 0.0 < res["freshness_score"] < 100.0


def test_build_renewal_queue_priority() -> None:
    q = mod.build_renewal_queue(FACTS, as_of="2026-12-26", warn_days=14, limit=5)
    assert q["total_needing_review"] == 3
    assert q["queue"][0]["id"] == "f1"
    assert q["queue"][0]["priority_rank"] == 1


def test_forecast_expiries_buckets() -> None:
    fc = mod.forecast_expiries(FACTS, as_of="2026-12-26", horizon_days=60, bucket_days=30)
    assert fc["already_expired"] == 2
    assert fc["total_upcoming"] == 1


def test_apply_renewals_updates_expiry() -> None:
    ren = mod.apply_renewals(FACTS, renew_ids=["f1"], as_of="2026-12-26")
    assert ren["renewed_count"] == 1
    f1 = next(x for x in ren["facts"] if x["id"] == "f1")
    assert f1["updated_at"] == "2026-12-26"
    assert f1["expires_at"] == "2027-01-02"


def test_validation_errors() -> None:
    assert mod.handle_tool("audit_freshness", {"facts": FACTS, "warn_days": -1})["ok"] is False
    assert mod.handle_tool("forecast_expiries", {"facts": FACTS, "horizon_days": 0})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"facts": FACTS, "as_of": "2026-12-26"}
    assert mod.main(["--tool", "audit_freshness", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["total_facts"] == 4
