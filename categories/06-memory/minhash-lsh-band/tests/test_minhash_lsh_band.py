import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


DOCS = [
    {"id": "d1", "text": "the quick brown fox jumps over the lazy dog"},
    {"id": "d2", "text": "the quick brown fox leaps over the lazy dog"},
    {"id": "d3", "text": "quantum mechanics and linear algebra textbook notes"},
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
    assert data["id"] == PLUGIN_ID == "superai-minhash-lsh-band"
    assert data["slug"] == "minhash-lsh-band"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_s_curve_stats_monotonic():
    resp = handle_tool("s_curve_stats", {"bands": 16, "rows": 4, "threshold": 0.5, "steps": 10})
    assert resp["ok"] is True
    res = resp["result"]
    probs = [pt["collision_prob"] for pt in res["curve"]]
    assert probs[0] == 0.0 and probs[-1] == 1.0
    assert probs == sorted(probs)
    assert 0.45 <= res["approx_threshold"] <= 0.55


def test_optimize_banding():
    resp = handle_tool("optimize_banding", {"target_threshold": 0.7, "max_hashes": 100})
    assert resp["ok"] is True
    best = resp["result"]["best"]
    assert best["bands"] * best["rows"] <= 100
    assert abs(best["approx_threshold"] - 0.7) < 0.15


def test_minhash_signatures_accuracy():
    resp = handle_tool("minhash_signatures", {"documents": DOCS, "num_hashes": 80, "shingle_k": 3})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["mae"] < 0.12
    assert res["pairs"][0]["estimated_jaccard"] > 0.5


def test_find_candidate_pairs_catches_near_dup():
    resp = handle_tool("find_candidate_pairs", {"documents": DOCS, "bands": 16, "rows": 4, "true_threshold": 0.5})
    assert resp["ok"] is True
    res = resp["result"]
    assert {"doc_a": "d1", "doc_b": "d2"} in res["candidates"]
    assert res["recall"] == 1.0


def test_compare_configs():
    resp = handle_tool(
        "compare_configs",
        {"configs": [{"bands": 16, "rows": 4}, {"bands": 4, "rows": 16}], "threshold": 0.5},
    )
    assert resp["ok"] is True
    assert resp["result"]["best"]["bands"] == 16


def test_cjk_minhash_support():
    cjk = [
        {"id": "c1", "text": "知识图谱与记忆索引系统设计"},
        {"id": "c2", "text": "知识图谱与记忆索引架构设计"},
    ]
    resp = handle_tool("minhash_signatures", {"documents": cjk, "num_hashes": 64, "shingle_k": 2})
    assert resp["ok"] is True
    assert resp["result"]["pairs"][0]["exact_jaccard"] > 0.5


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("s_curve_stats", {"bands": 0, "rows": 4})["ok"] is False
    assert handle_tool("minhash_signatures", {"documents": [{"id": "only", "text": "one"}]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "optimize_banding", "--args", json.dumps({"target_threshold": 0.6})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "optimize_banding", "--args", "{bad"])
    assert rc_bad == 2
