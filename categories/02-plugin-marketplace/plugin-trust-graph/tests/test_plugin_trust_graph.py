"""Tests for plugin-trust-graph."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_EDGES = [
    {"source": "root-ca", "target": "verifier-core", "weight": 0.95, "kind": "attestation"},
    {"source": "verifier-core", "target": "pub-alpha", "weight": 0.9, "kind": "attestation"},
    {"source": "pub-alpha", "target": "plug-one", "weight": 0.95, "kind": "publish"},
    {"source": "pub-alpha", "target": "plug-two", "weight": 0.85, "kind": "publish"},
    {"source": "plug-one", "target": "plug-three", "weight": 0.8, "kind": "dependency"},
    # Cycle back should converge safely
    {"source": "plug-three", "target": "plug-one", "weight": 0.9, "kind": "dependency"},
    # Isolated unverified component
    {"source": "unknown-pub", "target": "plug-orphan", "weight": 1.0, "kind": "publish"},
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
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-trust-graph"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_propagate_trust_scores_with_cycle() -> None:
    res = handle_tool(
        "propagate_trust_scores",
        {"roots": ["root-ca"], "edges": SAMPLE_EDGES, "decay": 0.9, "min_threshold": 0.5},
    )
    assert res["ok"] is True
    scores = res["result"]["scores"]
    assert scores["root-ca"] == 1.0
    assert scores["verifier-core"] == 0.855
    assert scores["pub-alpha"] < scores["verifier-core"]
    assert scores["plug-orphan"] == 0.0
    assert "plug-one" in res["result"]["trusted_nodes"]
    assert "plug-orphan" in res["result"]["untrusted_nodes"]


def test_detect_unverified_paths() -> None:
    res = handle_tool(
        "detect_unverified_paths",
        {
            "roots": ["root-ca"],
            "edges": SAMPLE_EDGES,
            "plugin_nodes": ["plug-one", "plug-two", "plug-three", "plug-orphan"],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["unverified_nodes"] == ["plug-orphan"]
    assert data["summary"]["verified_count"] == 3
    assert data["summary"]["all_verified"] is False


def test_detect_unverified_paths_min_weight() -> None:
    res = handle_tool(
        "detect_unverified_paths",
        {"roots": ["root-ca"], "edges": SAMPLE_EDGES, "min_edge_weight": 0.91},
    )
    assert res["ok"] is True
    assert "verifier-core" in res["result"]["verified_nodes"]
    assert "pub-alpha" in res["result"]["unverified_nodes"]


def test_compute_blast_radius() -> None:
    res = handle_tool(
        "compute_blast_radius",
        {"compromised": "pub-alpha", "edges": SAMPLE_EDGES},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["impacted_downstream"] == ["plug-one", "plug-three", "plug-two"]
    assert data["total_impacted_count"] == 4
    assert data["severity"] in {"high", "critical"}


def test_rank_trust_bottlenecks() -> None:
    res = handle_tool(
        "rank_trust_bottlenecks",
        {"roots": ["root-ca"], "edges": SAMPLE_EDGES, "top_k": 3},
    )
    assert res["ok"] is True
    top = res["result"]["bottlenecks"][0]
    assert top["node"] == "verifier-core"
    assert top["coverage_drop_count"] == 5
    assert "pub-alpha" in top["collateral_nodes"]


def test_render_trust_report_markdown() -> None:
    res = handle_tool(
        "render_trust_report",
        {"roots": ["root-ca"], "edges": SAMPLE_EDGES, "title": "Wave 16 Trust Audit"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 16 Trust Audit" in md
    assert "`verifier-core`" in md
    assert "Unverified nodes: **2**" in md


def test_errors_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("propagate_trust_scores", {"roots": ["a"], "edges": [], "decay": 1.5})["ok"] is False
    assert handle_tool("compute_blast_radius", {"compromised": [], "edges": []})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "compute_blast_radius", "--args", "{bad"]) == 2
    payload = json.dumps({"compromised": "root-ca", "edges": SAMPLE_EDGES})
    assert main(["--tool", "compute_blast_radius", "--args", payload]) == 0
