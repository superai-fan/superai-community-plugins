"""Unit tests for wiki-orphan-graph plugin."""

from __future__ import annotations

import json

import pytest

from src.wiki_orphan_graph import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_wiki_graph,
    find_orphan_and_dead_ends,
    handle_tool_call,
    main,
    rank_pages_pagerank,
    render_sitemap_mermaid,
)

PAGES = [
    {"path": "index.md", "title": "Home", "markdown": "Start at [Guide](guide.md) and [[FAQ]]."},
    {"path": "guide.md", "title": "Guide", "markdown": "Back to [[Home]] or see [[FAQ]]. Also check [Dead](missing.md)."},
    {"path": "faq.md", "title": "FAQ", "markdown": "Short answer."},
    {"path": "island.md", "title": "Island", "markdown": "Nobody links here."},
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wiki-orphan-graph"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_wiki_graph",
        "rank_pages_pagerank",
        "find_orphan_and_dead_ends",
        "render_sitemap_mermaid",
    }


def test_build_wiki_graph_md_and_wikilinks() -> None:
    g = build_wiki_graph(PAGES)
    assert g["node_count"] == 4
    assert g["edge_count"] == 4
    assert len(g["broken_links"]) == 1
    assert g["in_degree"]["faq.md"] == 2


def test_rank_pages_pagerank_sums_to_one() -> None:
    pr = rank_pages_pagerank(PAGES, damping=0.85, iterations=40)
    total = sum(r["score"] for r in pr["rankings"])
    assert total == pytest.approx(1.0, abs=0.01)
    assert pr["top_hub"] == "faq.md"


def test_find_orphan_and_dead_ends() -> None:
    res = find_orphan_and_dead_ends(PAGES, stub_max_chars=30)
    assert res["entry_paths"] == ["index.md"]
    assert res["orphan_pages"] == ["island.md"]
    assert res["isolated_pages"] == ["island.md"]
    assert "faq.md" in res["dead_end_pages"]
    assert "faq.md" in res["stub_pages"]


def test_render_sitemap_mermaid_classes() -> None:
    out = render_sitemap_mermaid(PAGES, direction="TD")
    md = out["mermaid"]
    assert md.startswith("flowchart TD")
    assert ":::orphan" in md
    assert ":::hub" in md
    assert "index_md --> guide_md" in md


def test_invalid_damping_raises() -> None:
    with pytest.raises(ValueError, match="damping"):
        rank_pages_pagerank(PAGES, damping=1.5)


def test_invalid_direction_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported direction"):
        render_sitemap_mermaid(PAGES, direction="RL")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("build_wiki_graph", {"pages": PAGES})
    assert out["node_count"] == 4
