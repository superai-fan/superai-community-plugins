import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


DOCS = [
    {"id": "d1", "title": "cache eviction policy", "tags": ["memory", "lru"], "body": "notes about storage"},
    {"id": "d2", "title": "weekly standup log", "tags": ["meeting"], "body": "eviction eviction mentioned briefly in meeting recap"},
    {"id": "d3", "title": "向量索引优化", "tags": ["记忆", "检索"], "body": "使用双语分词提升召回"},
]


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-bm25f-field-index"
    assert data["slug"] == "bm25f-field-index"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_index_stats():
    resp = handle_tool("build_index", {"documents": DOCS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["doc_count"] == 3
    assert res["vocab_size"] > 5


def test_search_bm25f_boosts_title_match():
    resp = handle_tool("search_bm25f", {"documents": DOCS, "query": "eviction"})
    assert resp["ok"] is True
    hits = resp["result"]["hits"]
    assert hits[0]["doc_id"] == "d1"


def test_search_bm25f_cjk_bigrams():
    resp = handle_tool("search_bm25f", {"documents": DOCS, "query": "向量索引"})
    assert resp["ok"] is True
    assert resp["result"]["hits"][0]["doc_id"] == "d3"


def test_explain_score_breakdown():
    resp = handle_tool("explain_score", {"documents": DOCS, "doc_id": "d1", "query": "cache eviction"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_score"] > 0
    assert len(res["terms"]) == 2
    assert "title" in res["terms"][0]["fields"]


def test_tune_field_weights():
    labeled = [{"query": "eviction", "relevant_ids": ["d1"]}]
    resp = handle_tool("tune_field_weights", {"documents": DOCS, "labeled_queries": labeled})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["best"]["mrr"] == 1.0
    assert len(res["results"]) == 4


def test_compare_vs_flat_bm25():
    resp = handle_tool("compare_vs_flat_bm25", {"documents": DOCS, "query": "eviction"})
    assert resp["ok"] is True
    assert resp["result"]["bm25f_order"][0] == "d1"


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("search_bm25f", {"documents": [], "query": "x"})["ok"] is False
    assert handle_tool("explain_score", {"documents": DOCS, "doc_id": "missing", "query": "x"})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "search_bm25f", "--args", json.dumps({"documents": DOCS, "query": "lru"})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["hits"][0]["doc_id"] == "d1"

    rc_bad = main(["--tool", "search_bm25f", "--args", "{bad"])
    assert rc_bad == 2
