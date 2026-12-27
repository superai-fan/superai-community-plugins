"""Tests for context-anchor-idx plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import context_anchor_idx as mod

DOC = """# Architecture Overview
System handles local retrieval and indexing with `BM25Engine`.

## Sharding Strategy
Consistent hashing rings keep TenantAlpha balanced across shards.

## Pruning Lifecycle
Memory decay applies Ebbinghaus curves to remove stale entries.
```python
# heading ignored inside code fence
# Not A Section
x = 1
```

## Security Posture
Zero network calls guarantee offline safety.
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-context-anchor-idx"
    assert manifest["slug"] == "context-anchor-idx"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_build_anchor_index_ignores_code_fence_headings() -> None:
    idx = mod.build_anchor_index(DOC)
    assert idx["anchor_count"] == 4
    titles = [a["title"] for a in idx["anchors"]]
    assert "Not A Section" not in titles
    assert "BM25Engine" in idx["anchors"][0]["symbols"]
    assert idx["anchors"][2]["code_blocks"] == 1


def test_render_skeleton_saves_tokens() -> None:
    sk = mod.render_skeleton(DOC, include_entities=True)
    assert sk["skeleton_tokens"] <= sk["full_tokens"]
    assert "A01 Architecture Overview" in sk["skeleton"]


def test_fetch_section_by_id_and_slug() -> None:
    s1 = mod.fetch_section(DOC, anchor_id="A02")
    assert s1["title"] == "Sharding Strategy"
    assert "TenantAlpha" in s1["body"]

    s2 = mod.fetch_section(DOC, slug="security-posture")
    assert s2["anchor_id"] == "A04"


def test_selective_read_budget_and_savings() -> None:
    res = mod.selective_read(DOC, "consistent hashing TenantAlpha", token_budget=60, max_sections=2)
    assert res["selected_count"] >= 1
    assert res["sections"][0]["slug"] == "sharding-strategy"
    assert res["token_savings_ratio"] > 0.4


def test_find_entity_anchors() -> None:
    hits = mod.find_entity_anchors(DOC, "BM25Engine")
    assert hits["hit_count"] == 1
    assert hits["anchors"][0]["matched_as"] == "symbol"


def test_validation_errors() -> None:
    assert mod.handle_tool("fetch_section", {"text": DOC})["ok"] is False
    assert mod.handle_tool("fetch_section", {"text": DOC, "anchor_id": "A99"})["ok"] is False
    assert mod.handle_tool("selective_read", {"text": DOC, "query": "  "})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"text": DOC, "anchor_id": "A04"}
    assert mod.main(["--tool", "fetch_section", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["title"] == "Security Posture"
