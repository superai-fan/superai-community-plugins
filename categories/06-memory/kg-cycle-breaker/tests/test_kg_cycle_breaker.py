import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


CYCLIC_EDGES = [
    {"id": "e1", "src": "cat", "dst": "feline", "rel": "is_a", "confidence": 0.95},
    {"id": "e2", "src": "feline", "dst": "mammal", "rel": "is_a", "confidence": 0.9},
    {"id": "e3", "src": "mammal", "dst": "cat", "rel": "is_a", "confidence": 0.25},
    {"id": "e4", "src": "mammal", "dst": "animal", "rel": "is_a", "confidence": 0.99},
    {"id": "e5", "src": "wheel", "dst": "wheel", "rel": "part_of", "confidence": 0.1},
    {"id": "e6", "src": "wheel", "dst": "car", "rel": "part_of", "confidence": 0.85},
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
    assert data["id"] == PLUGIN_ID == "superai-kg-cycle-breaker"
    assert data["slug"] == "kg-cycle-breaker"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_detect_cycles_and_relation_filter():
    resp = handle_tool("detect_cycles", {"edges": CYCLIC_EDGES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["is_dag"] is False
    assert res["self_loop_count"] == 1
    assert res["cyclic_scc_count"] == 1
    assert res["cycle_count"] == 2

    resp_part = handle_tool("detect_cycles", {"edges": CYCLIC_EDGES, "relation_types": ["part_of"]})
    assert resp_part["ok"] is True
    assert resp_part["result"]["self_loop_count"] == 1
    assert resp_part["result"]["cyclic_scc_count"] == 0


def test_compute_feedback_arc_set_prefers_low_confidence():
    resp = handle_tool("compute_feedback_arc_set", {"edges": CYCLIC_EDGES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["verified_dag"] is True
    assert set(res["remove_edge_ids"]) == {"e3", "e5"}
    assert res["pinned_broken"] == 0


def test_compute_feedback_arc_set_respects_pinned():
    edges = [
        {"id": "p1", "src": "x", "dst": "y", "rel": "is_a", "confidence": 0.1, "pinned": True},
        {"id": "p2", "src": "y", "dst": "x", "rel": "is_a", "confidence": 0.9, "pinned": False},
    ]
    resp = handle_tool("compute_feedback_arc_set", {"edges": edges, "protect_pinned": True})
    assert resp["ok"] is True
    assert resp["result"]["remove_edge_ids"] == ["p2"]
    assert resp["result"]["pinned_broken"] == 0


def test_restore_dag_auto_and_manual():
    resp = handle_tool("restore_dag", {"edges": CYCLIC_EDGES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["is_dag"] is True
    assert res["removed_edge_count"] == 2
    assert "cat" in res["roots"]
    assert "animal" in res["leaves"]
    assert len(res["topological_order"]) == res["node_count"]

    resp_bad = handle_tool("restore_dag", {"edges": CYCLIC_EDGES, "remove_edge_ids": []})
    assert resp_bad["ok"] is True
    assert resp_bad["result"]["is_dag"] is False


def test_explain_fixes_categories():
    edges = list(CYCLIC_EDGES) + [
        {"id": "m1", "src": "alpha", "dst": "beta", "rel": "is_a", "confidence": 0.8},
        {"id": "m2", "src": "beta", "dst": "alpha", "rel": "part_of", "confidence": 0.7},
    ]
    resp = handle_tool("explain_fixes", {"edges": edges})
    assert resp["ok"] is True
    actions = {ex["edge_id"]: ex["suggested_action"] for ex in resp["result"]["explanations"]}
    assert actions["e5"] == "remove_self_loop"
    assert actions["e3"] == "remove_low_confidence_edge"
    assert actions["m2"] == "change_relation"


def test_audit_hierarchy_health():
    resp = handle_tool("audit_hierarchy_health", {"edges": CYCLIC_EDGES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["is_currently_dag"] is False
    assert res["restored_dag_verified"] is True
    assert 0.0 <= res["dag_readiness_score"] < 100.0
    assert res["relation_cycle_counts"] == {"is_a": 1, "part_of": 1}

    clean = [{"id": "c1", "src": "a", "dst": "b", "rel": "is_a"}]
    resp_clean = handle_tool("audit_hierarchy_health", {"edges": clean})
    assert resp_clean["result"]["is_currently_dag"] is True
    assert resp_clean["result"]["dag_readiness_score"] == 100.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("detect_cycles", {"edges": "not-a-list"})["ok"] is False
    assert handle_tool("detect_cycles", {"edges": [{"src": "", "dst": "b"}]})["ok"] is False
    assert handle_tool("detect_cycles", {"edges": [{"src": "a", "dst": "b", "confidence": -1}]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "audit_hierarchy_health", "--args", json.dumps({"edges": CYCLIC_EDGES})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["restored_dag_verified"] is True

    rc_bad = main(["--tool", "detect_cycles", "--args", "invalid"])
    assert rc_bad == 2
