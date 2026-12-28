"""Tests for plugin-docs-index."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_DOCS = [
    {
        "plugin_id": "alpha-ledger",
        "doc_type": "README",
        "category": "market",
        "content": (
            "# Alpha Ledger\n"
            "## Features\n"
            "Immutable hash-chain 审计账本 verification.\n"
            "## Tools\n"
            "Verify ledger integrity.\n"
            "## CLI\n"
            "Run --list-tools.\n"
            "## Python API\n"
            "See [Features](#features) and [Missing](#nope) and [Peer](plugin:ghost-mod).\n"
            "## License\n"
            "MIT\n"
        ),
    },
    {
        "plugin_id": "beta-search",
        "doc_type": "SKILL",
        "category": "search",
        "content": (
            "# Beta Search\n"
            "## Features\n"
            "Fast inverted index ranking.\n"
            "See [Alpha](plugin:alpha-ledger).\n"
        ),
    },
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
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-docs-index"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_and_search_docs_index_en_and_zh() -> None:
    built = handle_tool("build_docs_index", {"documents": SAMPLE_DOCS})
    assert built["ok"] is True
    idx = built["result"]
    assert idx["doc_count"] == 2
    assert idx["vocab_size"] > 10

    en_hits = handle_tool("search_docs_index", {"index": idx, "query": "hash-chain ledger"})
    assert en_hits["ok"] is True
    assert en_hits["result"]["hits"][0]["plugin_id"] == "alpha-ledger"
    assert "**ledger**" in en_hits["result"]["hits"][0]["snippet"].lower()

    zh_hits = handle_tool("search_docs_index", {"index": idx, "query": "审计账本"})
    assert zh_hits["ok"] is True
    assert zh_hits["result"]["hits"][0]["plugin_id"] == "alpha-ledger"


def test_search_category_filter() -> None:
    res = handle_tool("search_docs_index", {"documents": SAMPLE_DOCS, "query": "features", "category": "search"})
    assert res["ok"] is True
    assert len(res["result"]["hits"]) == 1
    assert res["result"]["hits"][0]["plugin_id"] == "beta-search"


def test_audit_doc_coverage() -> None:
    res = handle_tool("audit_doc_coverage", {"documents": SAMPLE_DOCS})
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["doc_count"] == 2
    assert summary["full_coverage_count"] == 1
    assert summary["bilingual_count"] == 1
    by_id = {d["plugin_id"]: d for d in res["result"]["documents"]}
    assert by_id["alpha-ledger"]["coverage_pct"] == 100.0
    assert "license" in by_id["beta-search"]["missing_sections"]


def test_generate_doc_sitemap() -> None:
    res = handle_tool("generate_doc_sitemap", {"documents": SAMPLE_DOCS, "title": "Wave 17 Sitemap"})
    assert res["ok"] is True
    assert res["result"]["category_count"] == 2
    md = res["result"]["markdown"]
    assert "# Wave 17 Sitemap" in md
    assert "`alpha-ledger`" in md
    assert "`#features`" in md


def test_find_broken_doc_refs() -> None:
    res = handle_tool("find_broken_doc_refs", {"documents": SAMPLE_DOCS})
    assert res["ok"] is True
    assert res["result"]["summary"]["broken_count"] == 2
    reasons = {r["target"]: r["reason"] for r in res["result"]["broken_refs"]}
    assert reasons["#nope"] == "missing_anchor"
    assert reasons["plugin:ghost-mod"] == "missing_plugin_ref"


def test_empty_query_and_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("search_docs_index", {"documents": SAMPLE_DOCS, "query": "   "})["ok"] is False
    assert handle_tool("search_docs_index", {"query": "test"})["ok"] is False
    assert handle_tool("build_docs_index", {"documents": [{"content": "no id"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "audit_doc_coverage", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"documents": SAMPLE_DOCS})
    assert main(["--tool", "audit_doc_coverage", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["summary"]["doc_count"] == 2
