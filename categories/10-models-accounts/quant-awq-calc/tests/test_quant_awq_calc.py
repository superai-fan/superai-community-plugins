"""Tests for superai-quant-awq-calc."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-quant-awq-calc"
    assert manifest["slug"] == "quant-awq-calc"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/quant-awq-calc"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_quantize_rtn_bits_improves_sqnr() -> None:
    vals = [0.1 * i - 1.0 for i in range(21)]
    q4 = handle_tool("quantize_rtn", {"values": vals, "bits": 4})
    q8 = handle_tool("quantize_rtn", {"values": vals, "bits": 8})
    assert q4["ok"] is True and q8["ok"] is True
    assert q8["result"]["sqnr_db"] > q4["result"]["sqnr_db"]


def test_quantize_group_int4_with_salient_scaling() -> None:
    vals = [0.02 * ((i % 7) - 3) for i in range(128)]
    vals[5] = 1.5
    base = handle_tool("quantize_group_int4", {"values": vals, "group_size": 32})
    assert base["ok"] is True
    assert base["result"]["effective_bits_per_weight"] > 4.0
    awq = handle_tool("quantize_group_int4", {"values": vals, "group_size": 32, "salient_scale": 2.0, "salient_top_k": 1})
    assert awq["ok"] is True
    assert awq["result"]["method"] == "awq_lite_int4"
    assert awq["result"]["salient_channels_scaled"] == 1


def test_quantize_nf4_lite_cosine_high() -> None:
    vals = [0.05 * ((i % 11) - 5) for i in range(64)]
    res = handle_tool("quantize_nf4_lite", {"values": vals, "block_size": 32})
    assert res["ok"] is True
    assert res["result"]["cosine_similarity"] > 0.99


def test_compare_quant_methods_synthetic() -> None:
    res = handle_tool("compare_quant_methods", {"distribution": "outlier", "length": 256, "group_size": 64, "seed": 13})
    assert res["ok"] is True
    body = res["result"]
    assert len(body["methods"]) == 5
    assert body["best_quality_method"] == "fp8_e4m3_lite"
    assert body["best_4bit_sqnr_db"] > 10.0


def test_all_zero_tensor_safe() -> None:
    res = handle_tool("quantize_nf4_lite", {"values": [0.0] * 16, "block_size": 8})
    assert res["ok"] is True
    assert res["result"]["mse"] == 0.0


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("quantize_rtn", {"values": []})["ok"] is False
    assert handle_tool("quantize_rtn", {"values": [1.0], "bits": 1})["ok"] is False
    assert handle_tool("quantize_group_int4", {"values": [1.0], "group_size": 2})["ok"] is False
    assert handle_tool("compare_quant_methods", {"distribution": "uniform"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "compare_quant_methods", "--args", json.dumps({"distribution": "gaussian", "length": 64})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert len(out["result"]["methods"]) == 5
    assert main(["--tool", "quantize_rtn", "--args", "{bad"]) == 1
