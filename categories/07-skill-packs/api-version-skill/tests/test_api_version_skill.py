"""Tests for api-version-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import api_version_skill as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-api-version-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: api-version-skill" in skill
    assert "RFC 8594" in skill and "Sunset" in skill


def test_build_deprecation_headers() -> None:
    res = mod.build_deprecation_headers(
        "2026-12-01",
        "2027-06-01",
        successor_url="https://api.example.com/v2/orders",
        docs_url="https://example.com/docs/v2",
    )
    assert res["window_days"] == 182
    assert res["headers"]["Deprecation"].startswith("@")
    assert "GMT" in res["headers"]["Sunset"]
    assert 'rel="successor-version"' in res["headers"]["Link"]


def test_plan_sunset_timeline_compliance() -> None:
    ok = mod.plan_sunset_timeline("2026-12-01", "2027-06-15", tier="public")
    assert ok["window_compliant"] is True
    assert len(ok["milestones"]) == 5

    short = mod.plan_sunset_timeline("2026-12-01", "2027-01-15", tier="public")
    assert short["window_compliant"] is False
    assert short["min_required_days"] == 180


def test_audit_consumer_impact() -> None:
    res = mod.audit_consumer_impact([
        {"name": "web-app", "calls_per_day": 50000, "migrated": True},
        {"name": "legacy-cli", "calls_per_day": 12000, "migrated": False, "contact": "@cli-team"},
        {"name": "script", "calls_per_day": 50, "migrated": False},
    ])
    assert res["migrated_count"] == 1
    assert res["unmigrated_count"] == 2
    assert res["safe_to_sunset"] is False
    assert res["outreach_list"][0]["name"] == "legacy-cli"


def test_build_migration_checklist() -> None:
    res = mod.build_migration_checklist("v1", "v2", tier="public")
    assert len(res["checklist"]) >= 6


def test_render_deprecation_notice_envelope() -> None:
    out = mod.handle_tool(
        "render_deprecation_notice",
        {
            "api_name": "Orders API",
            "old_version": "v1",
            "new_version": "v2",
            "announce_date": "2026-12-01",
            "sunset_date": "2027-06-15",
            "tier": "public",
            "consumers": [{"name": "app", "calls_per_day": 1000, "migrated": True}],
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_deprecation_notice"
    assert "# API Deprecation Notice: Orders API" in out["result"]["markdown"]
    assert "## RFC 8594 Response Headers" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_deprecation_headers", {"deprecation_date": "2027-06-01", "sunset_date": "2026-12-01"})["ok"] is False
    assert mod.handle_tool("plan_sunset_timeline", {"announce_date": "bad", "sunset_date": "2027-01-01"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "plan_sunset_timeline", "--args", json.dumps({"announce_date": "2026-12-01", "sunset_date": "2027-02-01", "tier": "internal"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["window_compliant"] is True
