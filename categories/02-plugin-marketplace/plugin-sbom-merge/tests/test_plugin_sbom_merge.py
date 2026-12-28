"""Tests for plugin-sbom-merge."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_PLUGINS = [
    {"slug": "alpha-a", "version": "1.0.0", "license": "MIT", "category": "market", "dependencies": ["json", "math"]},
    {"slug": "beta-b", "version": "1.0.0", "license": "MIT", "category": "security", "dependencies": ["json", "hashlib", "custom_ext"]},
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
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-sbom-merge"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_merge_catalog_sbom_deterministic() -> None:
    one = handle_tool("merge_catalog_sbom", {"plugins": SAMPLE_PLUGINS})
    two = handle_tool("merge_catalog_sbom", {"plugins": list(reversed(SAMPLE_PLUGINS))})
    assert one["ok"] is True and two["ok"] is True
    assert one["result"]["sbom"]["serialNumber"] == two["result"]["sbom"]["serialNumber"]
    assert one["result"]["summary"]["plugin_count"] == 2
    assert one["result"]["summary"]["stdlib_component_count"] == 3
    assert one["result"]["summary"]["external_component_count"] == 1


def test_diff_sbom_snapshots() -> None:
    base = handle_tool("merge_catalog_sbom", {"plugins": SAMPLE_PLUGINS[:1]})["result"]["sbom"]
    updated_plugins = [
        {"slug": "alpha-a", "version": "1.1.0", "license": "Apache-2.0", "dependencies": ["json", "math"]},
        SAMPLE_PLUGINS[1],
    ]
    upd = handle_tool("merge_catalog_sbom", {"plugins": updated_plugins})["result"]["sbom"]
    diff = handle_tool("diff_sbom_snapshots", {"baseline": base, "updated": upd})
    assert diff["ok"] is True
    assert diff["result"]["summary"]["version_changed_count"] == 1
    assert diff["result"]["summary"]["license_changed_count"] == 1
    assert "application:beta-b" in diff["result"]["added"]


def test_summarize_license_mix() -> None:
    sbom = handle_tool("merge_catalog_sbom", {"plugins": SAMPLE_PLUGINS})["result"]["sbom"]
    res = handle_tool("summarize_license_mix", {"sbom": sbom})
    assert res["ok"] is True
    assert res["result"]["license_counts"]["MIT"] == 2
    assert res["result"]["summary"]["flagged_count"] == 1
    assert res["result"]["flagged_components"][0]["name"] == "custom_ext"


def test_trace_component_usage() -> None:
    sbom = handle_tool("merge_catalog_sbom", {"plugins": SAMPLE_PLUGINS})["result"]["sbom"]
    res = handle_tool("trace_component_usage", {"sbom": sbom, "component_name": "json"})
    assert res["ok"] is True
    assert res["result"]["used_by"] == ["alpha-a", "beta-b"]
    assert res["result"]["usage_share_pct"] == 100.0


def test_render_sbom_summary() -> None:
    res = handle_tool("render_sbom_summary", {"plugins": SAMPLE_PLUGINS, "title": "Wave 21 SBOM"})
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 21 SBOM" in md
    assert "CycloneDX 1.5" in md
    assert "`json`" in md


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("merge_catalog_sbom", {"plugins": "bad"})["ok"] is False
    assert handle_tool("diff_sbom_snapshots", {"baseline": {}, "updated": "bad"})["ok"] is False
    assert handle_tool("trace_component_usage", {"sbom": {}, "component_name": ""})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "merge_catalog_sbom", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "merge_catalog_sbom", "--args", json.dumps({"plugins": SAMPLE_PLUGINS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["summary"]["plugin_count"] == 2
