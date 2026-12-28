"""Tests for kms-envelope-sim plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-kms-envelope-sim"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/kms-envelope-sim"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_simulate_dek_cache_savings():
    res = handle_tool("simulate_dek_cache", {"encrypt_rps": 100, "cache_ttl_sec": 60, "max_messages_per_dek": 500})
    assert res["ok"] is True
    d = res["result"]
    assert d["limiting_factor"] == "max_messages"
    assert d["cache_hit_ratio"] > 0.99
    assert d["monthly_savings_usd"] > 0


def test_estimate_rewrap_blast_radius():
    res = handle_tool("estimate_rewrap_blast_radius", {"wrapped_dek_count": 20000, "records_per_dek": 10, "rewraps_per_sec": 200, "batch_size": 2500})
    assert res["ok"] is True
    d = res["result"]
    assert d["batch_count"] == 8
    assert d["estimated_duration_sec"] == 100.0
    assert d["blast_radius_tier"] == "medium"
    assert d["re_encrypts_data_payload"] is False


def test_validate_key_transition_allowed_and_blocked():
    ok = handle_tool("validate_key_transition", {"current_state": "enabled", "target_state": "pending_deletion", "pending_deletion_days": 30, "has_active_ciphertexts": True})
    assert ok["result"]["allowed"] is True
    assert len(ok["result"]["warnings"]) == 1

    bad1 = handle_tool("validate_key_transition", {"current_state": "destroyed", "target_state": "enabled"})
    assert bad1["result"]["allowed"] is False

    bad2 = handle_tool("validate_key_transition", {"current_state": "enabled", "target_state": "pending_deletion", "pending_deletion_days": 3})
    assert bad2["result"]["allowed"] is False


def test_audit_kms_key_policy():
    good = handle_tool("audit_kms_key_policy", {"keys": [{"id": "k1", "algorithm": "aes-256-gcm", "auto_rotation": True, "rotation_days": 90}]})
    assert good["result"]["compliant"] is True

    bad = handle_tool("audit_kms_key_policy", {"keys": [{"id": "k2", "algorithm": "aes-128-ecb", "auto_rotation": False, "deletion_protection": False, "min_deletion_window_days": 2}]})
    assert bad["result"]["compliant"] is False
    assert bad["result"]["high_or_critical_count"] == 4


def test_plan_rotation_cadence():
    res = handle_tool("plan_rotation_cadence", {"data_sensitivity": "critical", "wrapped_dek_count": 80000, "compliance_max_days": 60})
    assert res["ok"] is True
    d = res["result"]
    assert d["recommended_kek_rotation_days"] == 60
    assert d["rewrap_strategy"] == "lazy_on_read_plus_backfill"


def test_simulate_dek_cache_ttl_limited():
    res = handle_tool("simulate_dek_cache", {"encrypt_rps": 1, "cache_ttl_sec": 30, "max_messages_per_dek": 1000})
    assert res["result"]["limiting_factor"] == "ttl"


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("simulate_dek_cache", {"encrypt_rps": 0, "cache_ttl_sec": 10})["ok"] is False
    assert handle_tool("plan_rotation_cadence", {"data_sensitivity": "bogus"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "plan_rotation_cadence", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "plan_rotation_cadence", "--args", '{"data_sensitivity":"high"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["recommended_kek_rotation_days"] == 180
