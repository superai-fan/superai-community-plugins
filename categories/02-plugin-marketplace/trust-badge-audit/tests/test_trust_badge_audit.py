"""Tests for trust-badge-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import trust_badge_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

PLATINUM_SIGNALS = {
    "manifest_14_keys": True,
    "mit_license": True,
    "pure_stdlib": True,
    "zero_network": True,
    "red_findings": 0,
    "yellow_findings": 1,
    "tests_passed": 8,
    "tests_total": 8,
    "effective_loc": 320,
    "bilingual_docs": True,
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-trust-badge-audit"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_trust_signals() -> None:
    ev = mod.evaluate_trust_signals(PLATINUM_SIGNALS)
    assert ev["score"] == 100
    assert ev["failed_gates"] == []


def test_assign_trust_tier_all_levels() -> None:
    assert mod.assign_trust_tier("p", PLATINUM_SIGNALS)["tier"] == "platinum"
    gold = dict(PLATINUM_SIGNALS, effective_loc=250)
    assert mod.assign_trust_tier("g", gold)["tier"] == "gold"
    silver = dict(PLATINUM_SIGNALS, zero_network=False)
    assert mod.assign_trust_tier("s", silver)["tier"] == "silver"
    pending = dict(PLATINUM_SIGNALS, red_findings=1)
    assert mod.assign_trust_tier("x", pending)["tier"] == "pending"


def test_build_badge_metadata_safe_svg() -> None:
    badge = mod.build_badge_metadata("superai-demo", PLATINUM_SIGNALS, label='Trust <QA>')
    assert badge["tier"] == "platinum"
    assert "<script" not in badge["svg_snippet"].lower()
    assert "&lt;QA&gt;" in badge["svg_snippet"]


def test_batch_audit_trust_tiers() -> None:
    records = [
        {"plugin_id": "a", "signals": PLATINUM_SIGNALS},
        {"plugin_id": "b", "signals": dict(PLATINUM_SIGNALS, red_findings=2)},
    ]
    res = mod.batch_audit_trust_tiers(records)
    assert res["total"] == 2
    assert res["tier_counts"]["platinum"] == 1
    assert res["tier_counts"]["pending"] == 1


def test_diff_trust_snapshots() -> None:
    prev = [{"plugin_id": "a", "tier": "silver"}, {"plugin_id": "b", "tier": "platinum"}]
    curr = [{"plugin_id": "a", "tier": "platinum"}, {"plugin_id": "b", "tier": "gold"}, {"plugin_id": "c", "tier": "gold"}]
    diff = mod.diff_trust_snapshots(prev, curr)
    assert diff["upgraded"] == [{"plugin_id": "a", "from": "silver", "to": "platinum"}]
    assert diff["downgraded"] == [{"plugin_id": "b", "from": "platinum", "to": "gold"}]
    assert diff["added"] == ["c"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("evaluate_trust_signals", {"signals": PLATINUM_SIGNALS})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "evaluate_trust_signals"

    assert mod.handle_tool("evaluate_trust_signals", {"signals": {"red_findings": -1}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "assign_trust_tier", "--args", json.dumps({"plugin_id": "demo", "signals": PLATINUM_SIGNALS})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["tier"] == "platinum"

    assert mod.main(["--tool", "assign_trust_tier", "--args", "{bad"]) == 2
