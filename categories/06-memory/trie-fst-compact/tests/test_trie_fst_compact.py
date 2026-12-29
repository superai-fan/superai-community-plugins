import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


WORDS = [
    "walk", "walked", "walking",
    "talk", "talked", "talking",
    "jump", "jumped", "jumping",
    "play", "played", "playing",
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
    assert data["id"] == PLUGIN_ID == "superai-trie-fst-compact"
    assert data["slug"] == "trie-fst-compact"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_dawg_shares_suffixes():
    resp = handle_tool("build_dawg", {"words": WORDS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["word_count"] == 12
    assert res["dawg_states"] < res["trie_states"]
    assert res["state_reduction_ratio"] > 0.35


def test_exact_lookup_with_outputs():
    resp = handle_tool(
        "exact_lookup",
        {"words": WORDS, "outputs": {"walk": 10, "talking": 99}, "queries": ["walk", "talking", "wal", "sing"]},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["hit_count"] == 2
    assert res["results"][0] == {"query": "walk", "found": True, "output": 10}
    assert res["results"][2]["found"] is False


def test_prefix_lookup_sorted():
    resp = handle_tool("prefix_lookup", {"words": WORDS, "prefix": "walk"})
    assert resp["ok"] is True
    assert resp["result"]["matches"] == ["walk", "walked", "walking"]


def test_edit1_lookup_all_edit_types():
    words = ["cat", "hat", "cart", "act", "cats"]
    r_sub = handle_tool("edit1_lookup", {"words": words, "query": "bat"})
    found_sub = {m["word"] for m in r_sub["result"]["matches"]}
    assert {"cat", "hat"} == found_sub

    r_ins = handle_tool("edit1_lookup", {"words": words, "query": "cat"})
    assert "cart" in {m["word"] for m in r_ins["result"]["matches"]}
    assert "cats" in {m["word"] for m in r_ins["result"]["matches"]}

    r_tr = handle_tool("edit1_lookup", {"words": words, "query": "cta"})
    assert "cat" in {m["word"] for m in r_tr["result"]["matches"]}


def test_compression_report():
    resp = handle_tool("compression_report", {"words": WORDS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["states_saved_by_suffix_sharing"] > 0
    assert res["transition_reduction_ratio"] > 0.2


def test_cjk_words_support():
    cjk = ["记忆索引", "记忆检索", "向量索引", "向量检索"]
    resp = handle_tool("build_dawg", {"words": cjk})
    assert resp["ok"] is True
    assert resp["result"]["dawg_states"] < resp["result"]["trie_states"]


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("build_dawg", {"words": []})["ok"] is False
    assert handle_tool("edit1_lookup", {"words": WORDS, "query": ""})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "prefix_lookup", "--args", json.dumps({"words": WORDS, "prefix": "play"})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["match_count"] == 3

    rc_bad = main(["--tool", "prefix_lookup", "--args", "{bad"])
    assert rc_bad == 2
