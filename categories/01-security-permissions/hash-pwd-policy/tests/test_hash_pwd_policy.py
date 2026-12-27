"""Tests for hash-pwd-policy plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import hash_pwd_policy as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-hash-pwd-policy"
    assert manifest["slug"] == "hash-pwd-policy"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_score_weak_patterns_detected() -> None:
    res = mod.score_password_strength("qwerty1234aaa2025")
    issues = set(res["issues"])
    assert "keyboard_walk" in issues
    assert "sequential_run" in issues
    assert "repeated_characters" in issues
    assert "trailing_year" in issues
    assert res["strength"] in ("very_weak", "weak")


def test_score_strong_passphrase_passes() -> None:
    res = mod.score_password_strength("Copper-Lantern!Meadow#Quartz79")
    assert res["entropy_bits"] >= 80
    assert res["strength"] == "very_strong"
    assert res["crack_tier"] == "centuries"


def test_score_user_context_penalty() -> None:
    res = mod.score_password_strength("AliceMeadow99!#", user_context=["alice"])
    assert "contains_user_context" in res["issues"]


def test_audit_kdf_config_variants() -> None:
    bad = mod.audit_kdf_config({"algorithm": "md5", "static_salt": True, "salt_bytes": 4})
    assert bad["verdict"] == "block"
    ids = {f["id"] for f in bad["findings"]}
    assert {"KDF-FAST-HASH", "KDF-STATIC-SALT", "KDF-SHORT-SALT"} <= ids

    low_pb = mod.audit_kdf_config({"algorithm": "pbkdf2", "iterations": 50000, "hash": "sha1"})
    assert low_pb["verdict"] == "block"

    ok = mod.audit_kdf_config({"algorithm": "argon2id", "memory_kib": 65536, "time_cost": 3, "parallelism": 1, "salt_bytes": 16})
    assert ok["verdict"] == "pass"


def test_audit_password_policy() -> None:
    weak = mod.audit_password_policy({"min_length": 6, "max_length": 20, "check_breached_list": False, "forced_rotation_days": 30})
    assert weak["verdict"] == "block"
    ids = {f["id"] for f in weak["findings"]}
    assert {"POL-MIN-LEN-CRITICAL", "POL-MAX-LEN-LOW", "POL-NO-BREACH-CHECK", "POL-FREQUENT-ROTATION"} <= ids

    strong = mod.audit_password_policy({"min_length": 14, "max_length": 128, "check_breached_list": True, "forced_rotation_days": 0})
    assert strong["verdict"] == "pass"


def test_check_batch_strength_and_baselines() -> None:
    batch = mod.check_batch_strength(["abc123", "Cobalt$River*Falcon92#Pine"])
    assert batch["total"] == 2
    assert batch["weak_count"] == 1
    assert "abc123" not in json.dumps(batch)

    for tier in ("standard", "high", "critical"):
        b = mod.recommend_policy_baseline(tier)
        assert b["tier"] == tier
        assert b["baseline"]["recommended_kdf"]["algorithm"] == "argon2id"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("recommend_policy_baseline", {"tier": "nope"})["ok"] is False
    assert mod.handle_tool("check_batch_strength", {"candidates": []})["ok"] is False

    out = mod.handle_tool("audit_kdf_config", {"algorithm": "scrypt", "n": 32768, "r": 8, "salt_bytes": 16})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["verdict"] == "pass"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "recommend_policy_baseline", "--args", json.dumps({"tier": "high"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["baseline"]["min_length"] == 14
    assert mod.main(["--tool", "audit_kdf_config", "--args", "{bad"]) == 2
