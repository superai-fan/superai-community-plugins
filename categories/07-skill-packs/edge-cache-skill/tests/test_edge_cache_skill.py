"""Tests for edge-cache-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-edge-cache-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: edge-cache-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_cache_keys_flags_leaks_and_noise() -> None:
    res = handle_tool("audit_cache_keys", {
        "routes": [
            {
                "path": "/profile",
                "key_headers": ["Authorization", "User-Agent"],
                "key_query_params": ["utm_source", "tab"],
                "sort_query_params": False,
                "contains_pii": True,
                "public_cache": True,
            }
        ]
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["status"] == "BLOCKED"
    assert data["clean_routes"] == 0
    assert len(data["blockers"]) == 2
    assert any("utm_source" in w for w in data["warnings"])


def test_audit_cache_keys_clean() -> None:
    res = handle_tool("audit_cache_keys", {
        "routes": [
            {
                "path": "/static/app.js",
                "key_headers": ["Accept-Encoding"],
                "key_query_params": ["v"],
                "sort_query_params": True,
                "contains_pii": False,
            }
        ]
    })
    assert res["ok"] is True
    assert res["result"]["status"] == "READY"
    assert res["result"]["clean_routes"] == 1


def test_evaluate_ttl_policy_targets() -> None:
    good = handle_tool("evaluate_ttl_policy", {
        "routes": [{
            "path": "/catalog",
            "s_maxage": 120,
            "swr": 600,
            "sie": 3600,
            "origin_shield": True,
            "target_hit_ratio": 0.9,
            "observed_hit_ratio": 0.93,
        }]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("evaluate_ttl_policy", {
        "routes": [{
            "path": "/api/hot",
            "s_maxage": 0,
            "target_hit_ratio": 0.9,
            "observed_hit_ratio": 0.4,
        }]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_check_stampede_protection() -> None:
    res = handle_tool("check_stampede_protection", {
        "routes": [
            {
                "path": "/home",
                "peak_rps": 500,
                "coalescing_enabled": False,
                "ttl_jitter_pct": 0.0,
                "soft_expiry": False,
                "serve_stale_on_error": False,
            },
            {
                "path": "/docs",
                "peak_rps": 200,
                "coalescing_enabled": True,
                "ttl_jitter_pct": 10.0,
                "soft_expiry": True,
                "serve_stale_on_error": True,
                "origin_rate_limit": True,
            },
        ]
    })
    assert res["ok"] is True
    assert res["result"]["status"] == "BLOCKED"
    assert res["result"]["routes"][1]["protection_score"] == 100


def test_audit_purge_strategy_flags_global_flush() -> None:
    res = handle_tool("audit_purge_strategy", {
        "policies": [
            {"scope": "homepage", "mode": "flush_all", "surrogate_keys": False, "purge_sla_seconds": 30},
            {"scope": "product", "mode": "surrogate_key", "surrogate_keys": True, "purge_sla_seconds": 15, "audit_logging": True},
        ]
    })
    assert res["ok"] is True
    assert res["result"]["status"] == "BLOCKED"
    assert len(res["result"]["blockers"]) == 1


def test_render_review_and_error_handling() -> None:
    rep = handle_tool("render_edge_cache_review", {
        "service_name": "storefront-edge",
        "cache_key_routes": [{"path": "/items", "key_headers": ["Accept-Encoding"], "key_query_params": ["id"], "sort_query_params": True}],
        "ttl_routes": [{"path": "/items", "s_maxage": 60, "swr": 300, "sie": 600, "origin_shield": True}],
        "stampede_routes": [{"path": "/items", "peak_rps": 150, "coalescing_enabled": True, "ttl_jitter_pct": 10, "soft_expiry": True, "serve_stale_on_error": True}],
        "purge_policies": [{"scope": "items", "mode": "surrogate_key", "surrogate_keys": True, "purge_sla_seconds": 10, "audit_logging": True}],
    })
    assert rep["ok"] is True
    assert rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_cache_keys", {"routes": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    payload = json.dumps({"policies": [{"scope": "assets", "mode": "versioned_url", "purge_sla_seconds": 5, "audit_logging": True}]})
    assert main(["--tool", "audit_purge_strategy", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "audit_purge_strategy", "--args", "{bad"]) == 2
