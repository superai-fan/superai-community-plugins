"""Tests for catalog-graph-hub."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_NODES = [
    {"id": "core-schema", "category": "market"},
    {"id": "sec-gate", "category": "security"},
    {"id": "flow-exec", "category": "workflow"},
    {"id": "viz-card", "category": "visual"},
    {"id": "lone-wolf", "category": "misc"},
]

SAMPLE_EDGES = [
    {"source": "sec-gate", "target": "core-schema"},
    {"source": "flow-exec", "target": "core-schema"},
    {"source": "viz-card", "target": "core-schema"},
    {"source": "flow-exec", "target": "sec-gate"},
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
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-graph-hub"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_analyze_hub_centrality() -> None:
    res = handle_tool("analyze_hub_centrality", {"nodes": SAMPLE_NODES, "edges": SAMPLE_EDGES})
    assert res["ok"] is True
    top = res["result"]["top_hubs"][0]
    assert top["node"] == "core-schema"
    assert top["in_degree"] == 3


def test_detect_isolated_singletons() -> None:
    res = handle_tool("detect_isolated_singletons", {"nodes": SAMPLE_NODES, "edges": SAMPLE_EDGES})
    assert res["ok"] is True
    assert res["result"]["isolated_singletons"] == ["lone-wolf"]
    assert res["result"]["summary"]["component_count"] == 2
    assert res["result"]["summary"]["largest_component_size"] == 4


def test_find_bridge_categories() -> None:
    res = handle_tool("find_bridge_categories", {"nodes": SAMPLE_NODES, "edges": SAMPLE_EDGES})
    assert res["ok"] is True
    assert res["result"]["summary"]["bridge_edge_count"] == 4
    top_bridge = res["result"]["bridge_nodes"][0]
    assert top_bridge["node"] == "core-schema"
    assert top_bridge["span"] == 4


def test_recommend_starter_kits() -> None:
    res = handle_tool("recommend_starter_kits", {"nodes": SAMPLE_NODES, "edges": SAMPLE_EDGES, "kit_count": 2, "max_kit_size": 4})
    assert res["ok"] is True
    assert res["result"]["kits"][0]["anchor_hub"] == "core-schema"
    assert "sec-gate" in res["result"]["kits"][0]["members"]


def test_render_ecosystem_hub_report() -> None:
    res = handle_tool(
        "render_ecosystem_hub_report",
        {"nodes": SAMPLE_NODES, "edges": SAMPLE_EDGES, "title": "Wave 21 Hubs"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 21 Hubs" in md
    assert "`core-schema`" in md
    assert "`lone-wolf`" in md


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("analyze_hub_centrality", {"edges": SAMPLE_EDGES, "damping": 1.0})["ok"] is False
    assert handle_tool("detect_isolated_singletons", {"edges": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "analyze_hub_centrality", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"nodes": SAMPLE_NODES, "edges": SAMPLE_EDGES})
    assert main(["--tool", "analyze_hub_centrality", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["node_count"] == 5
