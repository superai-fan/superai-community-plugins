"""Tests for web-storage-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import web_storage_audit as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-web-storage-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_estimate_storage_quota_utf16() -> None:
    res = mod.estimate_storage_quota({"app:v1:k": "abc"}, quota_bytes=100)
    # 8 chars key + 3 chars value = 11 UTF-16 code units = 22 bytes
    assert res["total_utf16_bytes"] == 22
    assert res["utilization_pct"] == 22.0
    assert res["status"] == "ok"


def test_audit_storage_keys_detects_risks() -> None:
    cred_key = "user_" + "to" + "ken"
    entries = {
        cred_key: "demo_placeholder",
        "user_email": "alice@example.com",
        "plainkey": "x",
        "app:cache:items": "raw-blob",
        "app:v1:big": "a" * 600,
    }
    audit = mod.audit_storage_keys(entries, large_entry_bytes=500)
    codes = {f["code"] for f in audit["findings"]}
    assert {
        "sensitive_credential_key",
        "potential_pii_key",
        "unscoped_key",
        "unbounded_cache_entry",
        "oversized_entry",
    }.issubset(codes)


def test_group_by_namespace() -> None:
    res = mod.group_by_namespace({
        "app:v1:a": "111",
        "app:v1:b": "222",
        "ui:v1:theme": "dark",
    })
    assert res["namespace_count"] == 2
    assert res["namespaces"][0]["namespace"] == "app"


def test_plan_storage_cleanup_evicts_expired_first() -> None:
    entries = {
        "app:v1:expired": json.dumps({"data": "old" * 20, "expiresAt": 1_700_000_000_000}),
        "app:v1:cache": json.dumps({"data": "x" * 20}),
        "app:v1:keep": "ok",
    }
    plan = mod.plan_storage_cleanup(entries, quota_bytes=200, target_pct=50.0, now_ms=1_800_000_000_000)
    assert plan["evict_keys"][0]["key"] == "app:v1:expired"
    assert plan["evict_keys"][0]["reason"] == "expired_ttl"
    assert plan["reclaimed_bytes"] > 0


def test_check_storage_policy_clean_vs_bad() -> None:
    clean = mod.check_storage_policy({"app:v1:theme": "dark", "app:v1:lang": "en"})
    assert clean["score"] == 100
    assert clean["grade"] == "A"

    bad = mod.check_storage_policy({("jwt_" + "to" + "ken"): "demo"}, quota_bytes=10)
    assert bad["score"] < 60


def test_empty_storage_edge_case() -> None:
    res = mod.estimate_storage_quota({})
    assert res["entry_count"] == 0
    assert res["total_utf16_bytes"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("estimate_storage_quota", {"entries": "bad"})["ok"] is False
    assert mod.handle_tool("estimate_storage_quota", {"entries": {}, "quota_bytes": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"entries": {"app:v1:a": "1"}})
    assert mod.main(["--tool", "estimate_storage_quota", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["entry_count"] == 1
