"""Tests for note-link-resolver plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import note_link_resolver as mod

VAULT = [
    {
        "id": "n1",
        "title": "BM25 Guide",
        "aliases": ["BM25"],
        "content": "# BM25 Guide\n## Tuning\nUse [[RRF Fusion#Formula|RRF]] and ignore `[[CodeOnly]]` #search #ir",
    },
    {
        "id": "n2",
        "title": "RRF Fusion",
        "content": "# RRF Fusion\n## Formula\nCombines BM25 rankings cleanly. Broken ref: [[Missing Note]]. #search",
    },
    {
        "id": "n3",
        "title": "Orphan Note",
        "content": "Isolated memo with no links. Mentions RRF Fusion in plain text.",
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-note-link-resolver"
    assert manifest["slug"] == "note-link-resolver"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_extract_links_skips_code_and_parses_fields() -> None:
    content = "```\n[[Ignored]] #nope\n```\nLink [[Target#Sec|Alias]] and ![[Embed]] #mem"
    out = mod.extract_links(content)
    assert out["link_count"] == 2
    assert out["links"][0]["target"] == "Target"
    assert out["links"][0]["anchor"] == "Sec"
    assert out["links"][0]["alias"] == "Alias"
    assert out["links"][1]["embed"] is True
    assert out["tags"] == ["mem"]


def test_build_backlinks_resolves_graph() -> None:
    res = mod.build_backlinks(VAULT)
    assert res["note_count"] == 3
    assert res["outgoing"]["n1"] == ["n2"]
    assert res["backlinks"]["n2"] == ["n1"]
    assert res["broken_link_count"] == 1


def test_audit_vault_flags_issues() -> None:
    bad = VAULT + [
        {"id": "n4", "title": "BM25 Guide", "content": "See [[RRF Fusion#NoSuchAnchor]] and [[n4]]."},
    ]
    audit = mod.audit_vault(bad)
    assert audit["healthy"] is False
    assert len(audit["broken_links"]) == 1
    assert len(audit["missing_anchors"]) == 1
    assert audit["orphan_notes"] == ["n3"]
    assert len(audit["ambiguous_titles"]) == 1
    assert len(audit["self_links"]) == 1


def test_suggest_autolinks_finds_plain_mentions() -> None:
    sug = mod.suggest_autolinks(VAULT, min_title_length=3)
    pairs = {(s["from_id"], s["target_id"]) for s in sug["suggestions"]}
    assert ("n2", "n1") in pairs
    assert ("n3", "n2") in pairs


def test_graph_stats_counts_and_components() -> None:
    st = mod.graph_stats(VAULT, top_k=2)
    assert st["note_count"] == 3
    assert st["edge_count"] == 1
    assert st["component_count"] == 2
    assert st["top_notes"][0]["id"] == "n2"
    assert st["tag_counts"]["search"] == 2


def test_cjk_autolink_and_local_anchor() -> None:
    notes = [
        {"id": "c1", "title": "记忆检索", "content": "# 记忆检索\n## 概述\n见 [[#概述]] 与 [[#缺失]]"},
        {"id": "c2", "title": "架构总览", "content": "这里提到记忆检索模块的工作流程。"},
    ]
    sug = mod.suggest_autolinks(notes, min_title_length=2)
    assert any(s["from_id"] == "c2" and s["target_id"] == "c1" for s in sug["suggestions"])
    audit = mod.audit_vault(notes)
    assert len(audit["missing_anchors"]) == 1
    assert audit["missing_anchors"][0]["anchor"] == "缺失"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_backlinks", {"notes": [{"id": "a"}, {"id": "a"}]})["ok"] is False
    assert mod.handle_tool("extract_links", {"content": 123})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "extract_links", "--args", json.dumps({"content": "[[Alpha]] #kb"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["link_count"] == 1
