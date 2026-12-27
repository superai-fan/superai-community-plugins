import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-hll-theta-sketch"
    assert data["slug"] == "hll-theta-sketch"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_sketch_exact_and_sampling():
    small = [f"s_{i}" for i in range(20)]
    r_ex = handle_tool("build_sketch", {"items": small, "k": 64})
    assert r_ex["ok"] is True
    assert r_ex["result"]["mode"] == "exact"
    assert r_ex["result"]["estimate"] == 20.0
    assert r_ex["result"]["relative_error"] == 0.0

    big = [f"b_{i}" for i in range(600)]
    r_sm = handle_tool("build_sketch", {"items": big, "k": 64})
    assert r_sm["ok"] is True
    assert r_sm["result"]["mode"] == "sampling"
    assert r_sm["result"]["relative_error"] < 0.35
    assert r_sm["result"]["ci95_lower"] <= r_sm["result"]["estimate"] <= r_sm["result"]["ci95_upper"]


def test_set_operations_union_intersection_diff():
    left = [f"x_{i}" for i in range(300)]
    right = [f"x_{i}" for i in range(150, 450)]
    for op, exact in (("union", 450), ("intersection", 150), ("a_not_b", 150)):
        resp = handle_tool("set_operation", {"items_left": left, "items_right": right, "op": op, "k": 128})
        assert resp["ok"] is True
        assert resp["result"]["exact_cardinality"] == exact
        assert resp["result"]["relative_error"] < 0.35


def test_estimate_jaccard():
    left = [f"j_{i}" for i in range(400)]
    right = [f"j_{i}" for i in range(200, 600)]
    resp = handle_tool("estimate_jaccard", {"items_left": left, "items_right": right, "k": 128})
    assert resp["ok"] is True
    assert abs(resp["result"]["exact_jaccard"] - (200 / 600)) < 0.01
    assert resp["result"]["abs_error"] < 0.15


def test_error_curve_decreases_rse():
    items = [f"e_{i}" for i in range(500)]
    resp = handle_tool("error_curve", {"items": items, "k_values": [16, 64, 256]})
    assert resp["ok"] is True
    curve = resp["result"]["curve"]
    assert curve[0]["theoretical_rse"] > curve[-1]["theoretical_rse"]


def test_compare_vs_exact_saves_memory():
    items = [f"long_memory_key_{i}" for i in range(500)]
    resp = handle_tool("compare_vs_exact", {"items": items, "k": 64})
    assert resp["ok"] is True
    assert resp["result"]["memory_savings_ratio"] > 0.8


def test_empty_sketch():
    resp = handle_tool("build_sketch", {"items": [], "k": 16})
    assert resp["ok"] is True
    assert resp["result"]["estimate"] == 0.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("build_sketch", {"items": ["a"], "k": 2})["ok"] is False
    assert handle_tool("set_operation", {"items_left": ["a"], "items_right": ["b"], "op": "xor"})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "build_sketch", "--args", json.dumps({"items": ["a", "b", "c"], "k": 16})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["estimate"] == 3.0

    rc_bad = main(["--tool", "build_sketch", "--args", "{bad"])
    assert rc_bad == 2
