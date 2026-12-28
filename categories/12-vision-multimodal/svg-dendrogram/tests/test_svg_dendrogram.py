"""Tests for svg-dendrogram plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_dendrogram as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

VECTORS = {
    "Alpha": [0.0, 0.0],
    "Beta": [0.6, 0.2],
    "Gamma": [6.0, 6.0],
    "Delta": [6.5, 5.8],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-dendrogram"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_agglomerative_tree() -> None:
    tree = mod.compute_agglomerative_tree(vectors=VECTORS, linkage="average")
    assert tree["leaf_count"] == 4
    assert len(tree["merges"]) == 3


def test_cut_dendrogram_clusters_k2() -> None:
    cut = mod.cut_dendrogram_clusters(vectors=VECTORS, linkage="complete", k=2)
    assert cut["cluster_count"] == 2
    assert cut["assignments"]["Alpha"] == cut["assignments"]["Beta"]
    assert cut["assignments"]["Gamma"] == cut["assignments"]["Delta"]
    assert cut["assignments"]["Alpha"] != cut["assignments"]["Gamma"]


def test_compute_cophenetic_corr() -> None:
    cp = mod.compute_cophenetic_corr(vectors=VECTORS, linkage="average")
    assert cp["cophenetic_r"] > 0.95


def test_export_merge_markdown() -> None:
    md = mod.export_merge_markdown(vectors=VECTORS)
    assert "| Step | Left ID |" in md["markdown"]


def test_render_dendrogram_svg_accessible() -> None:
    res = mod.render_dendrogram_svg(vectors=VECTORS, k=2, title="Clusters <2>", theme="dark")
    assert res["accessible"] is True
    assert res["cluster_count"] == 2
    assert "&lt;2&gt;" in res["svg"]
    assert "<path" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_agglomerative_tree", {})["ok"] is False
    assert mod.handle_tool("compute_agglomerative_tree", {"vectors": {"Only": [1, 2]}})["ok"] is False
    assert mod.handle_tool("render_dendrogram_svg", {"vectors": VECTORS, "linkage": "ward"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"vectors": VECTORS, "k": 2})
    assert mod.main(["--tool", "cut_dendrogram_clusters", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["cluster_count"] == 2
