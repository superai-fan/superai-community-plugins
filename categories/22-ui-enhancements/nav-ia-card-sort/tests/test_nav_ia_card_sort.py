"""Unit tests for superai-nav-ia-card-sort."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_group_labels,
    cluster_cards_dendrogram,
    compute_similarity_matrix,
    handle_tool_call,
    render_similarity_svg,
)
from src.nav_ia_card_sort import main


def _sample_sessions() -> list[dict]:
    return [
        {"participant": "p1", "groups": {"Account": ["Profile", "Billing"], "Docs": ["API", "Guides"]}},
        {"participant": "p2", "groups": {"Account": ["Profile", "Billing"], "Help": ["API", "Guides"]}},
        {"participant": "p3", "groups": {"Settings": ["Profile", "Billing"], "Docs": ["API", "Guides"]}},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-nav-ia-card-sort"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_similarity_matrix",
        "cluster_cards_dendrogram",
        "analyze_group_labels",
        "render_similarity_svg",
    ]


def test_compute_similarity_matrix() -> None:
    res = compute_similarity_matrix(_sample_sessions())
    assert res["session_count"] == 3
    assert res["card_count"] == 4
    assert res["matrix"]["Profile"]["Billing"] == 100.0
    assert res["matrix"]["Profile"]["API"] == 0.0


def test_cluster_cards_dendrogram_splits_cleanly() -> None:
    res = cluster_cards_dendrogram(_sample_sessions(), threshold=50.0)
    assert res["group_count"] == 2
    assert ["API", "Guides"] in res["clusters"]
    assert ["Billing", "Profile"] in res["clusters"]
    assert "Profile" in res["dendrogram_ascii"]


def test_analyze_group_labels_consensus() -> None:
    res = analyze_group_labels(_sample_sessions(), [["Profile", "Billing"], ["API", "Guides"]])
    assert res["suggestions"][0]["recommended_label"] == "Account"
    assert res["suggestions"][1]["recommended_label"] == "Docs"


def test_render_similarity_svg_zero_cdn() -> None:
    res = render_similarity_svg(_sample_sessions(), title="IA <Test>")
    assert "<svg " in res["svg"]
    assert "IA &lt;Test&gt;" in res["svg"]
    assert "https://" not in res["svg"]
    assert "http://" not in res["svg"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        compute_similarity_matrix([])
    with pytest.raises(ValueError, match="no cards"):
        compute_similarity_matrix([{"groups": {"A": []}}])


def test_single_card_cluster() -> None:
    res = cluster_cards_dendrogram([{"groups": {"Solo": ["Home"]}}], threshold=50.0)
    assert res["group_count"] == 1
    assert res["clusters"] == [["Home"]]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_similarity_matrix", {"sessions": _sample_sessions()})
    assert res["card_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
