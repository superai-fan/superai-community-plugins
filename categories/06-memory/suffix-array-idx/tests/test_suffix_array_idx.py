import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


SAMPLE_DOCS = [
    {"id": "d1", "text": "banana bandana"},
    {"id": "d2", "text": "the quick brown banana jumps over the lazy dog"},
    {"id": "d3", "text": "记忆索引使用后缀数组快速检索后缀数组"},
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
    assert data["id"] == PLUGIN_ID == "superai-suffix-array-idx"
    assert data["slug"] == "suffix-array-idx"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_index_and_sa_sorted():
    resp = handle_tool("build_index", {"documents": [{"id": "a", "text": "banana"}]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["stats"]["doc_count"] == 1
    assert res["stats"]["total_chars"] == 6
    assert res["stats"]["max_lcp"] == 3  # "ana"
    assert len(res["sa"]) == 7  # 6 chars + 1 sentinel
    assert res["sa"][0] == 6  # sentinel sorts first


def test_search_substring_en_and_cjk():
    resp = handle_tool("search_substring", {"documents": SAMPLE_DOCS, "query": "banana"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_hits"] == 2
    assert res["counts_by_doc"] == {"d1": 1, "d2": 1}

    resp_cjk = handle_tool("search_substring", {"documents": SAMPLE_DOCS, "query": "后缀数组"})
    assert resp_cjk["ok"] is True
    assert resp_cjk["result"]["total_hits"] == 2
    assert resp_cjk["result"]["counts_by_doc"] == {"d3": 2}


def test_search_case_insensitive_and_doc_filter():
    resp = handle_tool(
        "search_substring",
        {"documents": SAMPLE_DOCS, "query": "BANANA", "case_sensitive": False, "doc_filter": ["d2"]},
    )
    assert resp["ok"] is True
    assert resp["result"]["total_hits"] == 1
    assert resp["result"]["hits"][0]["doc_id"] == "d2"
    assert resp["result"]["hits"][0]["matched"] == "banana"


def test_longest_repeated_cross_doc_and_intra():
    resp = handle_tool(
        "longest_repeated",
        {"documents": SAMPLE_DOCS, "min_len": 4, "cross_doc_only": True},
    )
    assert resp["ok"] is True
    patterns = resp["result"]["patterns"]
    assert any(p["substring"] == "banana" and p["doc_count"] == 2 for p in patterns)

    resp_intra = handle_tool(
        "longest_repeated",
        {"documents": [{"id": "c1", "text": "abracadabra"}], "min_len": 3},
    )
    assert resp_intra["ok"] is True
    assert resp_intra["result"]["patterns"][0]["substring"] == "abra"
    assert resp_intra["result"]["patterns"][0]["occurrences"] == 2


def test_count_distinct_substrings_exact():
    # "banana" (n=6): 21 total substrings - (1+3+0+0+2) = 15 distinct
    resp = handle_tool(
        "count_distinct_substrings",
        {"documents": [{"id": "b", "text": "banana"}], "ngram_len": 2, "top_k_ngrams": 3},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["corpus"]["total_substrings"] == 21
    assert res["corpus"]["distinct_substrings"] == 15
    assert res["top_ngrams"][0] == {"ngram": "an", "count": 2}
    assert res["top_ngrams"][1] == {"ngram": "na", "count": 2}


def test_extract_snippets_merges_overlapping():
    docs = [
        {"id": "x1", "text": "alpha beta gamma delta epsilon"},
        {"id": "x2", "text": "only alpha here"},
    ]
    resp = handle_tool(
        "extract_snippets",
        {"documents": docs, "queries": ["alpha", "beta"], "window_chars": 8},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["results"][0]["doc_id"] == "x1"
    assert res["results"][0]["coverage"] == 1.0
    assert len(res["results"][0]["snippets"]) == 1  # merged overlapping spans
    assert res["results"][1]["doc_id"] == "x2"
    assert res["results"][1]["coverage"] == 0.5


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown_tool", {})["ok"] is False
    assert handle_tool("build_index", {"documents": []})["ok"] is False
    assert handle_tool("search_substring", {"documents": SAMPLE_DOCS, "query": ""})["ok"] is False
    assert handle_tool("build_index", {"documents": [{"id": "d", "text": "a"}, {"id": "d", "text": "b"}]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    out_list = json.loads(capsys.readouterr().out)
    assert len(out_list["tools"]) == 5

    rc_run = main(["--tool", "search_substring", "--args", json.dumps({"documents": SAMPLE_DOCS, "query": "dog"})])
    assert rc_run == 0
    out_run = json.loads(capsys.readouterr().out)
    assert out_run["result"]["total_hits"] == 1

    rc_bad = main(["--tool", "search_substring", "--args", "{bad"])
    assert rc_bad == 2
