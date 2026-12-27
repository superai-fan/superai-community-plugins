"""Tests for catalog-alias-gen."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

CANONICAL = ["plugin-audit-pro", "registry-sync-v2", "schema-bridge"]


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
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-alias-gen"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_alias_table() -> None:
    res = handle_tool(
        "build_alias_table",
        {
            "canonical_slugs": CANONICAL,
            "legacy_slugs": ["reg-sync", "schema_bridg", "completely-xyz-999"],
            "explicit_map": {"reg-sync": "registry-sync-v2"},
            "min_similarity": 0.7,
        },
    )
    assert res["ok"] is True
    assert res["result"]["aliases"]["reg-sync"] == "registry-sync-v2"
    assert res["result"]["aliases"]["schema-bridg"] == "schema-bridge"
    assert res["result"]["unmatched"] == ["completely-xyz-999"]


def test_validate_alias_table_catches_all_hazards() -> None:
    aliases = {
        "loop-a": "loop-b",
        "loop-b": "loop-a",
        "self-x": "self-x",
        "dead-old": "ghost-target",
        "hop-1": "hop-2",
        "hop-2": "schema-bridge",
        "registry-sync-v2": "schema-bridge",
    }
    res = handle_tool("validate_alias_table", {"aliases": aliases, "canonical_slugs": CANONICAL})
    assert res["ok"] is True
    data = res["result"]
    assert data["valid"] is False
    assert data["summary"]["loop_count"] == 2
    assert data["summary"]["self_redirect_count"] == 1
    assert data["summary"]["dead_count"] == 1
    assert data["summary"]["chain_count"] == 1
    assert data["shadows_canonical"] == ["registry-sync-v2"]


def test_resolve_slug_alias() -> None:
    aliases = {"old-1": "old-2", "old-2": "schema-bridge"}
    exact = handle_tool("resolve_slug_alias", {"slug": "schema-bridge", "canonical_slugs": CANONICAL, "aliases": aliases})
    assert exact["result"]["method"] == "exact"
    chained = handle_tool("resolve_slug_alias", {"slug": "old-1", "canonical_slugs": CANONICAL, "aliases": aliases})
    assert chained["result"]["resolved"] == "schema-bridge"
    assert chained["result"]["method"] == "alias"
    fuzzy = handle_tool("resolve_slug_alias", {"slug": "plugin-audit-pr", "canonical_slugs": CANONICAL})
    assert fuzzy["result"]["resolved"] == "plugin-audit-pro"
    assert fuzzy["result"]["method"] == "fuzzy"


def test_flatten_redirect_chains() -> None:
    aliases = {"a1": "a2", "a2": "schema-bridge", "cyc1": "cyc2", "cyc2": "cyc1", "dead": "missing"}
    res = handle_tool("flatten_redirect_chains", {"aliases": aliases, "canonical_slugs": CANONICAL})
    assert res["ok"] is True
    assert res["result"]["flattened"] == {"a1": "schema-bridge", "a2": "schema-bridge"}
    assert set(res["result"]["dropped_loops"]) == {"cyc1", "cyc2"}
    assert res["result"]["dropped_dead"] == ["dead"]


def test_render_alias_report() -> None:
    res = handle_tool(
        "render_alias_report",
        {"aliases": {"old": "missing"}, "canonical_slugs": CANONICAL, "title": "Wave 22 Aliases"},
    )
    assert res["ok"] is True
    assert "# Wave 22 Aliases" in res["result"]["markdown"]
    assert "Dead Targets" in res["result"]["markdown"]


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("validate_alias_table", {"aliases": "bad", "canonical_slugs": CANONICAL})["ok"] is False
    assert handle_tool("resolve_slug_alias", {"slug": "", "canonical_slugs": CANONICAL})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "flatten_redirect_chains", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"aliases": {"x": "y", "y": "schema-bridge"}, "canonical_slugs": CANONICAL})
    assert main(["--tool", "flatten_redirect_chains", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["flattened"]["x"] == "schema-bridge"
