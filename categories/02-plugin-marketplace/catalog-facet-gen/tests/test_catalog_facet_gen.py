"""Tests for catalog-facet-gen."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_ENTRIES = [
    {
        "slug": "sec-gate",
        "name_en": "Sec Gate",
        "category": "安全与权限",
        "execution_mode": "local_bridge",
        "compat": ["superai", "mcp", "dsh"],
        "intent_tags": ["security", "policy", "audit"],
        "summary_en": "Policy gate and permission auditor.",
        "zero_trust_verified": True,
    },
    {
        "slug": "mkt-facet",
        "name_en": "Mkt Facet",
        "category": "插件市场与管理",
        "execution_mode": "cloud_mcp",
        "compat": ["superai", "mcp"],
        "intent_tags": ["facet", "index", "search"],
        "summary_en": "Marketplace navigation facet generator.",
        "zero_trust_verified": True,
    },
    {
        "slug": "viz-badge",
        "name_en": "Viz Badge",
        "category": "视觉与多模态",
        "execution_mode": "cloud_mcp",
        "compat": ["superai", "mcp", "dsh"],
        "intent_tags": ["svg", "badge", "chart"],
        "summary_en": "Accessible SVG badge renderer.",
        "zero_trust_verified": False,
    },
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
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-facet-gen"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_facet_taxonomy() -> None:
    res = handle_tool("build_facet_taxonomy", {"entries": SAMPLE_ENTRIES})
    assert res["ok"] is True
    data = res["result"]
    assert data["total_entries"] == 3
    assert data["verified_count"] == 2
    assert data["facets"]["execution_mode"] == {"cloud_mcp": 2, "local_bridge": 1}
    assert data["facets"]["compat"]["superai"] == 3


def test_generate_starter_shelves() -> None:
    res = handle_tool("generate_starter_shelves", {"entries": SAMPLE_ENTRIES, "per_shelf": 3})
    assert res["ok"] is True
    by_id = {s["shelf_id"]: s for s in res["result"]["shelves"]}
    assert [i["slug"] for i in by_id["local-first-audit"]["items"]] == ["sec-gate"]
    assert by_id["cross-host-ready"]["total_matches"] == 2


def test_build_synonym_packs() -> None:
    res = handle_tool(
        "build_synonym_packs",
        {"entries": SAMPLE_ENTRIES, "extra_groups": [["badge", "shield", "徽章"]]},
    )
    assert res["ok"] is True
    assert res["result"]["summary"]["active_pack_count"] >= 4
    by_id = {p["pack_id"]: p for p in res["result"]["packs"]}
    assert "security" in by_id["syn-security"]["matched_catalog_tags"]
    assert "badge" in by_id["syn-custom-1"]["matched_catalog_tags"]


def test_filter_by_facets() -> None:
    res = handle_tool(
        "filter_by_facets",
        {"entries": SAMPLE_ENTRIES, "execution_mode": "cloud_mcp", "verified_only": True, "query": "facet"},
    )
    assert res["ok"] is True
    assert res["result"]["matched_count"] == 1
    assert res["result"]["items"][0]["slug"] == "mkt-facet"


def test_render_navigation_report() -> None:
    res = handle_tool("render_navigation_report", {"entries": SAMPLE_ENTRIES, "title": "Wave 20 Facets"})
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 20 Facets" in md
    assert "Local-First Audit & Lint" in md


def test_errors_and_empty() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("build_facet_taxonomy", {"entries": "bad"})["ok"] is False
    empty = handle_tool("build_facet_taxonomy", {"entries": []})
    assert empty["ok"] is True and empty["result"]["total_entries"] == 0


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "build_facet_taxonomy", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "build_facet_taxonomy", "--args", json.dumps({"entries": SAMPLE_ENTRIES})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_entries"] == 3
