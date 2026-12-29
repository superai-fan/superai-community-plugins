"""Tests for plugin-sunset-hub plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_sunset_hub as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

ENTRIES = [
    {"slug": "old-a", "status": "grace_period", "eol_date": "2026-11-01", "grace_days": 30, "replacement_slug": "mid-b", "migrated_users": 95, "total_users": 100},
    {"slug": "mid-b", "status": "announced", "eol_date": "2027-02-01", "grace_days": 30, "replacement_slug": "new-c", "migrated_users": 40, "total_users": 100},
    {"slug": "stuck-d", "status": "extended", "eol_date": "2026-10-01", "grace_days": 30, "replacement_slug": "", "migrated_users": 20, "total_users": 100},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-sunset-hub"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_sunset_registry() -> None:
    ok = mod.validate_sunset_registry(ENTRIES)
    assert ok["valid"] is True
    assert ok["warning_count"] == 1

    bad = [{"slug": "x", "status": "bogus", "eol_date": "bad", "grace_days": -1, "migrated_users": 5, "total_users": 2}]
    res = mod.validate_sunset_registry(bad)
    assert res["valid"] is False
    assert res["error_count"] >= 3


def test_compute_migration_progress() -> None:
    res = mod.compute_migration_progress(ENTRIES)
    assert res["total_users"] == 300
    assert res["migrated_users"] == 155
    assert res["overall_migration_pct"] == 51.67


def test_resolve_redirect_map_flatten_and_cycle() -> None:
    res = mod.resolve_redirect_map(ENTRIES, active_slugs=["new-c"])
    assert res["valid"] is True
    assert res["redirects"] == {"old-a": "new-c", "mid-b": "new-c"}

    cyc = [{"slug": "a", "replacement_slug": "b"}, {"slug": "b", "replacement_slug": "a"}]
    bad = mod.resolve_redirect_map(cyc)
    assert bad["valid"] is False
    assert len(bad["cycles"]) == 2


def test_evaluate_eol_gates() -> None:
    res = mod.evaluate_eol_gates(ENTRIES, as_of_date="2026-12-26", min_migration_pct=90.0)
    by_slug = {e["slug"]: e["gate"] for e in res["entries"]}
    assert by_slug["old-a"] == "ready_to_archive"
    assert by_slug["mid-b"] == "scheduled"
    assert by_slug["stuck-d"] == "blocked_low_migration"


def test_render_sunset_dashboard() -> None:
    dash = mod.render_sunset_dashboard(ENTRIES, as_of_date="2026-12-26", title="EOL Board")
    assert "# EOL Board" in dash["markdown"]
    assert "`ready_to_archive`" in dash["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compute_migration_progress", {"entries": ENTRIES})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compute_migration_progress"

    assert mod.handle_tool("evaluate_eol_gates", {"entries": ENTRIES, "as_of_date": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_migration_progress", "--args", json.dumps({"entries": [ENTRIES[0]]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["overall_migration_pct"] == 95.0

    assert mod.main(["--tool", "compute_migration_progress", "--args", "{bad"]) == 2
