"""Tests for registry-tag-graph."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_PLUGINS = [
    {"id": "sec-audit", "intent_tags": ["security", "audit", "policy"]},
    {"id": "sec-gate", "intent_tags": ["security", "audit", "policy", "compliance"]},
    {"id": "sec-sbom", "intent_tags": ["security", "sbom", "sec-policy"]},
    {"id": "viz-bar", "intent_tags": ["svg", "chart", "visual"]},
    {"id": "viz-line", "intent_tags": ["svg", "chart", "visual", "rare-one"]},
    {"id": "no-tags", "intent_tags": []},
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
    assert manifest["id"] == PLUGIN_ID == "superai-registry-tag-graph"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_tag_cooccurrence() -> None:
    res = handle_tool("build_tag_cooccurrence", {"plugins": SAMPLE_PLUGINS, "min_count": 2})
    assert res["ok"] is True
    data = res["result"]
    assert data["plugin_count"] == 6
    assert data["total_edges"] >= 4
    top_pair = (data["edges"][0]["source"], data["edges"][0]["target"])
    assert top_pair in {("audit", "policy"), ("audit", "security"), ("chart", "svg"), ("chart", "visual"), ("policy", "security"), ("svg", "visual")}


def test_recommend_related_plugins_by_id_and_tags() -> None:
    by_id = handle_tool("recommend_related_plugins", {"plugins": SAMPLE_PLUGINS, "plugin_id": "sec-audit", "top_k": 2})
    assert by_id["ok"] is True
    assert by_id["result"]["recommendations"][0]["plugin_id"] == "sec-gate"
    by_tags = handle_tool("recommend_related_plugins", {"plugins": SAMPLE_PLUGINS, "seed_tags": ["svg", "chart"]})
    assert by_tags["ok"] is True
    assert {r["plugin_id"] for r in by_tags["result"]["recommendations"]} == {"viz-bar", "viz-line"}


def test_detect_orphan_tags_and_near_dups() -> None:
    plugins = [
        {"id": "p1", "intent_tags": ["rate-limit", "unique-a"]},
        {"id": "p2", "intent_tags": ["ratelimit", "shared"]},
        {"id": "p3", "intent_tags": ["shared"]},
        {"id": "p4", "intent_tags": []},
    ]
    res = handle_tool("detect_orphan_tags", {"plugins": plugins, "similarity_threshold": 0.85})
    assert res["ok"] is True
    data = res["result"]
    assert "unique-a" in {o["tag"] for o in data["orphan_tags"]}
    assert data["untagged_plugins"] == ["p4"]
    assert any(p["left"] == "rate-limit" and p["right"] == "ratelimit" for p in data["near_duplicates"])


def test_cluster_bundle_themes() -> None:
    res = handle_tool("cluster_bundle_themes", {"plugins": SAMPLE_PLUGINS, "min_jaccard": 0.5, "min_cooccurrence": 2})
    assert res["ok"] is True
    assert res["result"]["summary"]["theme_count"] == 2
    tag_sets = [set(th["tags"]) for th in res["result"]["themes"]]
    assert {"security", "audit", "policy"} in tag_sets
    assert {"svg", "chart", "visual"} in tag_sets


def test_render_tag_graph_report() -> None:
    res = handle_tool(
        "render_tag_graph_report",
        {"plugins": SAMPLE_PLUGINS, "title": "Wave 18 Tag Graph"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 18 Tag Graph" in md
    assert "Candidate Bundle Themes" in md
    assert res["result"]["theme_count"] == 2


def test_errors_and_edge_cases() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("build_tag_cooccurrence", {"plugins": "bad"})["ok"] is False
    assert handle_tool("recommend_related_plugins", {"plugins": SAMPLE_PLUGINS, "plugin_id": "missing"})["ok"] is False
    assert handle_tool("recommend_related_plugins", {"plugins": SAMPLE_PLUGINS})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "cluster_bundle_themes", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"plugins": SAMPLE_PLUGINS, "min_jaccard": 0.5, "min_cooccurrence": 2})
    assert main(["--tool", "cluster_bundle_themes", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["summary"]["theme_count"] == 2
