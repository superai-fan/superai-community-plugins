import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


VECS = [
    {"id": "a1", "vec": [1.0, 0.1, 0.0, 0.0]},
    {"id": "a2", "vec": [0.95, 0.2, 0.05, 0.0]},
    {"id": "b1", "vec": [0.0, 0.0, 1.0, 0.1]},
    {"id": "b2", "vec": [0.0, 0.05, 0.9, 0.25]},
    {"id": "c1", "vec": [0.0, 1.0, 0.0, 0.0]},
    {"id": "c2", "vec": [0.1, 0.95, 0.0, 0.05]},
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
    assert data["id"] == PLUGIN_ID == "superai-lsh-cosine-index"
    assert data["slug"] == "lsh-cosine-index"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_index_stats():
    resp = handle_tool("build_index", {"vectors": VECS, "num_tables": 4, "num_bits": 4})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["vector_count"] == 6
    assert res["used_buckets"] >= 4


def test_query_approx_finds_exact_match():
    resp = handle_tool(
        "query_approx",
        {"vectors": VECS, "query": [1.0, 0.1, 0.0, 0.0], "k": 2, "num_tables": 6, "num_bits": 4, "num_probes": 2},
    )
    assert resp["ok"] is True
    ids = [n["id"] for n in resp["result"]["neighbors"]]
    assert ids[0] == "a1"
    assert resp["result"]["neighbors"][0]["cosine"] == 1.0


def test_evaluate_recall_high_with_multiprobe():
    queries = [[1.0, 0.1, 0.0, 0.0], [0.0, 0.0, 1.0, 0.1]]
    resp = handle_tool(
        "evaluate_recall",
        {"vectors": VECS, "queries": queries, "k": 2, "num_tables": 6, "num_bits": 4, "num_probes": 3},
    )
    assert resp["ok"] is True
    assert resp["result"]["recall_at_k"] >= 0.8


def test_tune_multiprobe_returns_sweep():
    queries = [[1.0, 0.15, 0.0, 0.0], [0.0, 0.9, 0.0, 0.05]]
    resp = handle_tool(
        "tune_multiprobe",
        {"vectors": VECS, "queries": queries, "k": 2, "table_options": [2, 4], "probe_options": [1, 3]},
    )
    assert resp["ok"] is True
    assert len(resp["result"]["results"]) == 4
    assert "recommended" in resp["result"]


def test_explain_hash_similar_vs_orthogonal():
    sim = handle_tool("explain_hash", {"vec_a": [1.0, 0.1, 0.0, 0.0], "vec_b": [0.99, 0.12, 0.0, 0.0], "num_tables": 4, "num_bits": 8})
    orth = handle_tool("explain_hash", {"vec_a": [1.0, 0.0, 0.0, 0.0], "vec_b": [0.0, 0.0, 0.0, 1.0], "num_tables": 4, "num_bits": 8})
    assert sim["ok"] is True and orth["ok"] is True
    avg_sim = sum(t["hamming_distance"] for t in sim["result"]["tables"]) / 4.0
    avg_orth = sum(t["hamming_distance"] for t in orth["result"]["tables"]) / 4.0
    assert avg_sim < avg_orth


def test_single_vector_hash_explain():
    resp = handle_tool("explain_hash", {"vec_a": [1.0, 2.0, 3.0], "num_tables": 2, "num_bits": 4})
    assert resp["ok"] is True
    assert len(resp["result"]["tables"][0]["bits_a"]) == 4


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("build_index", {"vectors": []})["ok"] is False
    assert handle_tool("query_approx", {"vectors": VECS, "query": [1.0, 2.0]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "build_index", "--args", json.dumps({"vectors": VECS})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "build_index", "--args", "{bad"])
    assert rc_bad == 2
