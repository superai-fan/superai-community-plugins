import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


ITEMS = [[i * 10, f"val_{i}"] for i in range(1, 21)]


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-skip-list-mem"
    assert data["slug"] == "skip-list-mem"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_skip_ops_insert_delete_search():
    resp = handle_tool(
        "skip_ops",
        {"items": ITEMS, "deletes": [50, 999], "searches": [50, 100, 125]},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["stats"]["node_count"] == 19
    assert res["delete_results"] == {"50": True, "999": False}
    smap = {s["key"]: s["found"] for s in res["search_results"]}
    assert smap == {50: False, 100: True, 125: False}


def test_range_scan_inclusive_and_exclusive():
    r_inc = handle_tool("range_scan", {"items": ITEMS, "low": 30, "high": 60})
    assert r_inc["ok"] is True
    assert [m["key"] for m in r_inc["result"]["matches"]] == [30, 40, 50, 60]

    r_exc = handle_tool(
        "range_scan",
        {"items": ITEMS, "low": 30, "high": 60, "inclusive_low": False, "inclusive_high": False},
    )
    assert [m["key"] for m in r_exc["result"]["matches"]] == [40, 50]


def test_neighbors_exact_and_between():
    resp = handle_tool("neighbors", {"items": [[10, "a"], [20, "b"], [30, "c"]], "queries": [20, 25, 5, 40]})
    assert resp["ok"] is True
    r20, r25, r5, r40 = resp["result"]["results"]
    assert r20["predecessor"]["key"] == 10
    assert r20["floor"]["key"] == 20
    assert r20["successor"]["key"] == 30
    assert r25["floor"]["key"] == 20 and r25["ceiling"]["key"] == 30
    assert r5["predecessor"] is None and r5["ceiling"]["key"] == 10
    assert r40["floor"]["key"] == 30 and r40["successor"] is None


def test_level_stats_deterministic():
    r1 = handle_tool("level_stats", {"items": ITEMS, "seed": 99})
    r2 = handle_tool("level_stats", {"items": ITEMS, "seed": 99})
    assert r1["ok"] is True
    assert r1["result"] == r2["result"]
    assert r1["result"]["nodes_per_level"][0] == 20


def test_benchmark_search_beats_linear():
    big_items = [[i, i] for i in range(200)]
    resp = handle_tool("benchmark_search", {"items": big_items, "queries": [10, 50, 120, 195]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["hit_count"] == 4
    assert res["speedup_ratio"] > 2.0


def test_string_keys_and_overwrite():
    items = [["beta", 1], ["alpha", 2], ["beta", 99]]
    resp = handle_tool("range_scan", {"items": items, "low": "alpha", "high": "gamma"})
    assert resp["ok"] is True
    assert resp["result"]["matches"] == [{"key": "alpha", "value": 2}, {"key": "beta", "value": 99}]


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("level_stats", {"items": [], "p": 1.5})["ok"] is False
    assert handle_tool("neighbors", {"items": ITEMS, "queries": []})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "level_stats", "--args", json.dumps({"items": ITEMS})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "level_stats", "--args", "{bad"])
    assert rc_bad == 2
