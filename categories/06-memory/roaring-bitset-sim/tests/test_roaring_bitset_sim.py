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
    assert data["id"] == PLUGIN_ID == "superai-roaring-bitset-sim"
    assert data["slug"] == "roaring-bitset-sim"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_roaring_all_three_container_types():
    run_vals = list(range(100, 150))  # chunk 0: single run -> 6 bytes
    array_vals = [65536 + i * 10 for i in range(5)]  # chunk 1: sparse array -> 10 bytes
    bitmap_vals = [131072 + i * 2 for i in range(6000)]  # chunk 2: non-run dense -> 8192 bytes bitmap
    resp = handle_tool("build_roaring", {"values": run_vals + array_vals + bitmap_vals})
    assert resp["ok"] is True
    types = resp["result"]["container_types"]
    assert types["run"] == 1
    assert types["array"] == 1
    assert types["bitmap"] == 1
    assert resp["result"]["compression_ratio_vs_uint32"] > 2.0


def test_set_algebra_ops():
    bms = {
        "a": [1, 2, 3, 4, 65536],
        "b": [3, 4, 5, 65536],
    }
    r_and = handle_tool("set_algebra", {"bitmaps": bms, "names": ["a", "b"], "op": "and"})
    assert r_and["ok"] is True and r_and["result"]["values"] == [3, 4, 65536]

    r_or = handle_tool("set_algebra", {"bitmaps": bms, "names": ["a", "b"], "op": "or"})
    assert r_or["result"]["values"] == [1, 2, 3, 4, 5, 65536]

    r_xor = handle_tool("set_algebra", {"bitmaps": bms, "names": ["a", "b"], "op": "xor"})
    assert r_xor["result"]["values"] == [1, 2, 5]

    r_sub = handle_tool("set_algebra", {"bitmaps": bms, "names": ["a", "b"], "op": "andnot"})
    assert r_sub["result"]["values"] == [1, 2]


def test_rank_select_and_contains():
    vals = [10, 20, 30, 65540, 65550]
    resp = handle_tool(
        "rank_select",
        {"values": vals, "contains": [20, 25, 65540], "rank": [5, 20, 65540], "select": [0, 3, 10]},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["contains"] == {"20": True, "25": False, "65540": True}
    assert res["rank"] == {"5": 0, "20": 2, "65540": 4}
    assert res["select"] == {"0": 10, "3": 65540, "10": None}


def test_run_optimize_saves_bytes():
    vals = list(range(1000, 2000))
    resp = handle_tool("run_optimize", {"values": vals})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["bytes_saved"] > 1900
    assert res["types_after"]["run"] == 1


def test_benchmark_memory_sparse_and_clustered():
    vals = list(range(0, 500)) + [1_000_000, 5_000_000]
    resp = handle_tool("benchmark_memory", {"values": vals})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["most_compact"] == "roaring"
    assert res["bytes"]["roaring"] < res["bytes"]["dense_bitset"]


def test_empty_bitmap():
    resp = handle_tool("build_roaring", {"values": []})
    assert resp["ok"] is True
    assert resp["result"]["cardinality"] == 0
    assert resp["result"]["roaring_bytes"] == 0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("build_roaring", {"values": [-1]})["ok"] is False
    assert handle_tool("set_algebra", {"bitmaps": {"a": [1]}, "names": ["missing"], "op": "and"})["ok"] is False
    assert handle_tool("set_algebra", {"bitmaps": {"a": [1]}, "names": ["a"], "op": "nand"})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "build_roaring", "--args", json.dumps({"values": [1, 2, 3, 4]})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["cardinality"] == 4

    rc_bad = main(["--tool", "build_roaring", "--args", "{bad"])
    assert rc_bad == 2
