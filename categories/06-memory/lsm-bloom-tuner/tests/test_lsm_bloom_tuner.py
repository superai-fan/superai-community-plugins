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
    assert data["id"] == PLUGIN_ID == "superai-lsm-bloom-tuner"
    assert data["slug"] == "lsm-bloom-tuner"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_optimize_monkey_bits_improves_lookup_io():
    resp = handle_tool("optimize_monkey_bits", {"num_levels": 5, "size_ratio": 10, "avg_bits_per_key": 10.0})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["monkey"]["expected_zero_lookup_io"] < res["uniform"]["expected_zero_lookup_io"]
    assert res["improvement_pct"] > 10.0
    assert res["monkey"]["bits_per_level"][0] > res["monkey"]["bits_per_level"][-1]


def test_pareto_sweep_returns_frontier():
    resp = handle_tool("pareto_sweep", {"size_ratios": [4, 8, 12], "bloom_bits": [6, 10, 14]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_evaluated"] == 9
    assert 1 <= res["pareto_count"] <= 9


def test_size_block_cache_allocation():
    resp = handle_tool("size_block_cache", {"total_ram_mb": 64.0, "num_keys": 1_000_000, "bloom_bits_per_key": 10.0})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["fits_metadata_in_ram"] is True
    assert res["data_cache_mb"] > 50.0


def test_compare_strategies():
    resp = handle_tool("compare_strategies", {"num_keys": 2_000_000, "size_ratio": 10})
    assert resp["ok"] is True
    by_s = {s["strategy"]: s for s in resp["result"]["strategies"]}
    assert by_s["tiered"]["write_amp"] < by_s["leveled"]["write_amp"]
    assert by_s["leveled"]["space_amp"] < by_s["tiered"]["space_amp"]


def test_recommend_lsm_config_feasible_and_strict():
    ok = handle_tool("recommend_lsm_config", {"max_read_amp": 2.0, "max_write_amp": 30.0, "max_space_amp": 1.5})
    assert ok["ok"] is True
    assert ok["result"]["feasible"] is True
    assert ok["result"]["recommendation"]["strategy"] in ("leveled", "hybrid", "tiered")

    tight = handle_tool("recommend_lsm_config", {"max_read_amp": 1.0001, "max_write_amp": 0.1, "max_space_amp": 1.01})
    assert tight["ok"] is True
    assert tight["result"]["feasible"] is False


def test_size_block_cache_metadata_overflow():
    resp = handle_tool("size_block_cache", {"total_ram_mb": 0.5, "num_keys": 2_000_000, "bloom_bits_per_key": 12.0})
    assert resp["ok"] is True
    assert resp["result"]["fits_metadata_in_ram"] is False
    assert resp["result"]["data_cache_mb"] == 0.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("optimize_monkey_bits", {"num_levels": 0})["ok"] is False
    assert handle_tool("size_block_cache", {"total_ram_mb": -1, "num_keys": 100})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "compare_strategies", "--args", json.dumps({"size_ratio": 8})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "compare_strategies", "--args", "{bad"])
    assert rc_bad == 2
