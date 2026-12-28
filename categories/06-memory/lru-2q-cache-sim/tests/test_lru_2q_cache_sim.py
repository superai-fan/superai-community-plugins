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
    assert data["id"] == PLUGIN_ID == "superai-lru-2q-cache-sim"
    assert data["slug"] == "lru-2q-cache-sim"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_simulate_cache_basic_hits():
    trace = ["a", "b", "c", "a", "b", "d", "a"]
    resp = handle_tool("simulate_cache", {"trace": trace, "capacity": 3, "policy": "lru"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["requests"] == 7
    assert res["hits"] == 3
    assert res["misses"] == 4
    assert len(res["hit_ratio_curve"]) >= 1


def test_compare_policies_all_four():
    resp = handle_tool("compare_policies", {"capacity": 12, "num_requests": 400, "scan_prob": 0.25, "seed": 7})
    assert resp["ok"] is True
    res = resp["result"]
    assert len(res["ranking"]) == 4
    assert res["winner"] == res["ranking"][0]["policy"]


def test_generate_mixed_trace():
    resp = handle_tool("generate_mixed_trace", {"num_requests": 300, "key_space": 40, "scan_prob": 0.3, "seed": 11})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["num_requests"] == 300
    assert res["scan_requests"] > 0


def test_sweep_capacity_monotonic_lru():
    trace = handle_tool("generate_mixed_trace", {"num_requests": 250, "key_space": 30, "scan_prob": 0.1})["result"]["trace"]
    resp = handle_tool("sweep_capacity", {"trace": trace, "capacities": [4, 8, 16, 32]})
    assert resp["ok"] is True
    lru_rates = [p["hit_rate"] for p in resp["result"]["curves"]["lru"]]
    assert lru_rates[-1] >= lru_rates[0]


def test_analyze_scan_resistance_beats_lru():
    resp = handle_tool("analyze_scan_resistance", {"capacity": 12, "hot_keys": 10, "scan_len": 40, "warmup_reqs": 160, "post_reqs": 100})
    assert resp["ok"] is True
    by_pol = {r["policy"]: r["post_scan_hit_rate"] for r in resp["result"]["ranking"]}
    assert by_pol["tinylfu_lite"] >= by_pol["lru"]


def test_two_q_and_tinylfu_direct():
    trace = ["h1", "h2", "h1", "h2"] * 5 + [f"s{i}" for i in range(25)] + ["h1", "h2"]
    r_2q = handle_tool("simulate_cache", {"trace": trace, "capacity": 6, "policy": "two_q"})
    r_tl = handle_tool("simulate_cache", {"trace": trace, "capacity": 6, "policy": "tinylfu_lite"})
    assert r_2q["ok"] is True and r_tl["ok"] is True
    assert r_tl["result"]["admissions_rejected"] >= 0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("simulate_cache", {"trace": [], "capacity": 4})["ok"] is False
    assert handle_tool("simulate_cache", {"trace": ["a"], "capacity": 0})["ok"] is False
    assert handle_tool("simulate_cache", {"trace": ["a"], "policy": "bogus"})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "compare_policies", "--args", json.dumps({"capacity": 8, "num_requests": 100})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "simulate_cache", "--args", "{bad"])
    assert rc_bad == 2
