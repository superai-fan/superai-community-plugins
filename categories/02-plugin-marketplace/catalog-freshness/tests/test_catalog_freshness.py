"""Tests for catalog-freshness."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_PLUGINS = [
    {"id": "fresh-ok", "category": "market", "last_release_date": "2026-12-01", "open_issues": 1, "maintainers": 3, "releases_last_year": 6},
    {"id": "aging-mid", "category": "market", "last_release_date": "2026-08-01", "open_issues": 5, "maintainers": 2},
    {"id": "stale-sec", "category": "security", "last_release_date": "2026-05-01", "open_issues": 8, "open_security_issues": 2, "maintainers": 1},
    {"id": "old-gone", "category": "security", "last_release_date": "2025-01-01", "open_issues": 15, "maintainers": 0},
    {"id": "dep-v1", "category": "legacy", "last_release_date": "2026-10-01", "deprecated": True, "replacement": "dep-v2"},
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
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
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-freshness"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_evaluate_plugin_freshness() -> None:
    res = handle_tool(
        "evaluate_plugin_freshness",
        {"plugin": SAMPLE_PLUGINS[0], "as_of_date": "2026-12-26"},
    )
    assert res["ok"] is True
    assert res["result"]["status"] == "active"
    assert res["result"]["health_score"] >= 95.0


def test_scan_catalog_staleness_all_tiers() -> None:
    res = handle_tool(
        "scan_catalog_staleness",
        {"plugins": SAMPLE_PLUGINS, "as_of_date": "2026-12-26"},
    )
    assert res["ok"] is True
    counts = res["result"]["summary"]["status_counts"]
    assert counts == {"active": 1, "aging": 1, "stale": 1, "abandoned": 1, "deprecated": 1}


def test_plan_archive_candidates() -> None:
    res = handle_tool(
        "plan_archive_candidates",
        {"plugins": SAMPLE_PLUGINS, "as_of_date": "2026-12-26", "notice_days": 60},
    )
    assert res["ok"] is True
    assert res["result"]["summary"]["candidate_count"] == 3
    assert res["result"]["summary"]["immediate_count"] == 1
    by_id = {c["plugin_id"]: c for c in res["result"]["candidates"]}
    assert by_id["dep-v1"]["replacement"] == "dep-v2"
    assert by_id["old-gone"]["target_archive_date"] == "2027-02-24"


def test_compute_maintenance_debt() -> None:
    res = handle_tool(
        "compute_maintenance_debt",
        {"plugins": SAMPLE_PLUGINS, "as_of_date": "2026-12-26"},
    )
    assert res["ok"] is True
    assert res["result"]["summary"]["hotspot_category"] == "security"
    assert res["result"]["summary"]["total_debt_points"] > 10.0


def test_render_freshness_report() -> None:
    res = handle_tool(
        "render_freshness_report",
        {"plugins": SAMPLE_PLUGINS, "as_of_date": "2026-12-26", "title": "Wave 18 Freshness"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 18 Freshness" in md
    assert "`old-gone`" in md
    assert "dep-v2" in md


def test_errors_and_empty_catalog() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("evaluate_plugin_freshness", {})["ok"] is False
    assert handle_tool("evaluate_plugin_freshness", {"plugin": {"id": "x", "last_release_date": "bad"}})["ok"] is False
    empty = handle_tool("scan_catalog_staleness", {"plugins": []})
    assert empty["ok"] is True and empty["result"]["summary"]["total_plugins"] == 0


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "scan_catalog_staleness", "--args", "{bad"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"plugins": SAMPLE_PLUGINS[:2], "as_of_date": "2026-12-26"})
    assert main(["--tool", "scan_catalog_staleness", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["summary"]["total_plugins"] == 2
