import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


MERGES = [
    {"a": "alice", "b": "a_smith", "reason": "same_email", "confidence": 0.95},
    {"a": "a_smith", "b": "user_01", "reason": "same_id", "confidence": 0.9},
    {"a": "bob", "b": "b_lee", "reason": "alias", "confidence": 0.8},
    {"a": "alice", "b": "user_01", "reason": "redundant_hint", "confidence": 0.7},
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
    assert data["id"] == PLUGIN_ID == "superai-union-find-cluster"
    assert data["slug"] == "union-find-cluster"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_clusters_and_singletons():
    resp = handle_tool("build_clusters", {"nodes": ["solo"], "merges": MERGES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["node_count"] == 6
    assert res["component_count"] == 3
    assert res["merges_applied"] == 3
    assert res["redundant_merges"] == 1
    assert set(res["clusters"][0]["members"]) == {"alice", "a_smith", "user_01"}


def test_check_equivalence_with_proof_path():
    resp = handle_tool(
        "check_equivalence",
        {"merges": MERGES, "queries": [["alice", "user_01"], ["alice", "bob"]]},
    )
    assert resp["ok"] is True
    r0, r1 = resp["result"]["results"]
    assert r0["equivalent"] is True
    assert r0["hops"] == 2
    assert r0["proof_path"][0]["reason"] == "same_email"
    assert r1["equivalent"] is False
    assert r1["proof_path"] == []


def test_rollback_replay_restores_exact_state():
    ops = [
        {"op": "union", "a": "x", "b": "y"},
        {"op": "snapshot", "name": "cp1"},
        {"op": "union", "a": "y", "b": "z"},
        {"op": "connected", "a": "x", "b": "z"},
        {"op": "rollback", "name": "cp1"},
        {"op": "connected", "a": "x", "b": "z"},
        {"op": "connected", "a": "x", "b": "y"},
    ]
    resp = handle_tool("rollback_replay", {"ops": ops})
    assert resp["ok"] is True
    trace = resp["result"]["trace"]
    assert trace[3]["result"] is True
    assert trace[5]["result"] is False
    assert trace[6]["result"] is True


def test_component_stats_mega_cluster_alert():
    merges = [["n0", "n1"], ["n1", "n2"], ["n2", "n3"]]
    resp = handle_tool("component_stats", {"nodes": ["n4"], "merges": merges, "giant_ratio_threshold": 0.6})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["giant_component_ratio"] == 0.8
    assert res["mega_cluster_warning"] is True
    assert res["singleton_count"] == 1


def test_explain_merge_tree():
    resp = handle_tool("explain_merge_tree", {"merges": MERGES, "entity": "user_01"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["component_size"] == 3
    assert len(res["tree_edges"]) == 2


def test_self_equivalence_and_unknown_node():
    resp = handle_tool("check_equivalence", {"merges": [], "queries": [["solo", "solo"]]})
    assert resp["ok"] is True
    assert resp["result"]["results"][0]["equivalent"] is True
    assert resp["result"]["results"][0]["hops"] == 0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("check_equivalence", {"merges": [], "queries": []})["ok"] is False
    assert handle_tool("rollback_replay", {"ops": [{"op": "rollback", "name": "missing"}]})["ok"] is False
    assert handle_tool("explain_merge_tree", {"merges": [], "entity": ""})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "build_clusters", "--args", json.dumps({"merges": MERGES})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["component_count"] == 2

    rc_bad = main(["--tool", "build_clusters", "--args", "{bad"])
    assert rc_bad == 2
