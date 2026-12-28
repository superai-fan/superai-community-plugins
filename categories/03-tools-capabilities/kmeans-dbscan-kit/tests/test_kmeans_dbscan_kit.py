"""Tests for superai-kmeans-dbscan-kit."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent

BLOBS = [
    [0.0, 0.0], [0.2, 0.1], [-0.1, 0.2], [0.1, -0.1],
    [10.0, 10.0], [10.2, 9.9], [9.8, 10.1], [10.1, 10.2],
    [0.0, 10.0], [0.2, 10.1], [-0.1, 9.9], [0.1, 10.2],
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-kmeans-dbscan-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/kmeans-dbscan-kit")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_kmeans_separates_three_blobs() -> None:
    res = handle_tool("kmeans_fit", {"points": BLOBS, "k": 3, "seed": 42})
    assert res["ok"] is True
    data = res["result"]
    assert data["silhouette_score"] > 0.9
    assert data["davies_bouldin_index"] < 0.2
    assert sorted(data["cluster_sizes"].values()) == [4, 4, 4]


def test_dbscan_finds_clusters_and_noise() -> None:
    pts = BLOBS + [[50.0, 50.0]]
    res = handle_tool("dbscan_fit", {"points": pts, "eps": 1.0, "min_samples": 2})
    assert res["ok"] is True
    data = res["result"]
    assert data["cluster_count"] == 3
    assert data["noise_count"] == 1
    assert data["labels"][-1] == -1


def test_evaluate_clustering_good_vs_mixed() -> None:
    good = handle_tool("evaluate_clustering", {"points": BLOBS[:8], "labels": [0, 0, 0, 0, 1, 1, 1, 1]})["result"]
    bad = handle_tool("evaluate_clustering", {"points": BLOBS[:8], "labels": [0, 1, 0, 1, 0, 1, 0, 1]})["result"]
    assert good["silhouette_score"] > 0.9
    assert bad["silhouette_score"] < 0.1


def test_elbow_sweep_recommends_three() -> None:
    res = handle_tool("elbow_sweep", {"points": BLOBS, "k_min": 2, "k_max": 5, "seed": 7})
    assert res["ok"] is True
    assert res["result"]["recommended_k"] == 3
    assert res["result"]["curve"][0]["wcss"] > res["result"]["curve"][1]["wcss"]


def test_kmeans_single_cluster() -> None:
    res = handle_tool("kmeans_fit", {"points": [[0, 0], [2, 0]], "k": 1})
    assert res["ok"] is True
    assert res["result"]["centroids"] == [[1.0, 0.0]]
    assert res["result"]["silhouette_score"] is None


def test_kmeans_deterministic_seed() -> None:
    r1 = handle_tool("kmeans_fit", {"points": BLOBS, "k": 3, "seed": 123})
    r2 = handle_tool("kmeans_fit", {"points": BLOBS, "k": 3, "seed": 123})
    assert r1["result"]["labels"] == r2["result"]["labels"]


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("kmeans_fit", {"points": [[0, 0]], "k": 3})["ok"] is False
    assert handle_tool("dbscan_fit", {"points": [[0, 0]], "eps": -1})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "kmeans_fit", "--args", '{"points":[[0,0],[0.1,0],[5,5],[5.1,5]],"k":2}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["silhouette_score"] > 0.9
    assert main(["--tool", "kmeans_fit", "--args", "{bad"]) == 1
