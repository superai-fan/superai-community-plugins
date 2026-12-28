"""Tests for superai-lora-param-calc."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-lora-param-calc"
    assert manifest["slug"] == "lora-param-calc"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/lora-param-calc"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_calc_lora_and_dora_params() -> None:
    lora = handle_tool("calc_lora_params", {"base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "rank": 16, "mode": "lora"})
    dora = handle_tool("calc_lora_params", {"base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "rank": 16, "mode": "dora"})
    assert lora["ok"] is True and dora["ok"] is True
    assert dora["result"]["trainable_params"] > lora["result"]["trainable_params"]
    assert lora["result"]["trainable_ratio_pct"] < 1.0


def test_estimate_vram_checkpointing_saves_memory() -> None:
    no_ckpt = handle_tool(
        "estimate_training_vram",
        {"mode": "qlora", "base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "rank": 16, "grad_checkpointing": False, "seq_len": 2048},
    )
    with_ckpt = handle_tool(
        "estimate_training_vram",
        {"mode": "qlora", "base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "rank": 16, "grad_checkpointing": True, "seq_len": 2048},
    )
    assert no_ckpt["ok"] is True and with_ckpt["ok"] is True
    assert with_ckpt["result"]["total_vram_gb"] < no_ckpt["result"]["total_vram_gb"]


def test_compare_finetune_modes() -> None:
    res = handle_tool(
        "compare_finetune_modes",
        {"base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "ffn_dim": 11008, "rank": 16, "gpu_vram_gb": 24},
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["lowest_vram_mode"] == "qlora"
    assert "qlora" in body["fitting_modes"]
    assert "full" not in body["fitting_modes"]


def test_recommend_rank_config_feasible_and_too_small() -> None:
    ok_res = handle_tool(
        "recommend_rank_config",
        {"base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "gpu_vram_gb": 24},
    )
    assert ok_res["ok"] is True
    assert ok_res["result"]["feasible"] is True
    assert ok_res["result"]["recommended"]["total_vram_gb"] <= 24.0

    tiny = handle_tool(
        "recommend_rank_config",
        {"base_params_b": 70, "num_layers": 80, "hidden_dim": 8192, "gpu_vram_gb": 8},
    )
    assert tiny["ok"] is True
    assert tiny["result"]["feasible"] is False


def test_8bit_optimizer_smaller_than_adamw() -> None:
    a32 = handle_tool("estimate_training_vram", {"mode": "lora", "base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "rank": 32, "optimizer": "adamw"})
    a8 = handle_tool("estimate_training_vram", {"mode": "lora", "base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "rank": 32, "optimizer": "adamw_8bit"})
    assert a8["result"]["vram_breakdown_gb"]["optimizer_states"] < a32["result"]["vram_breakdown_gb"]["optimizer_states"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("calc_lora_params", {"base_params_b": 7, "num_layers": 4, "hidden_dim": 64, "rank": 0})["ok"] is False
    assert handle_tool("calc_lora_params", {"base_params_b": 7, "num_layers": 4, "hidden_dim": 64, "rank": 8, "target_modules": ["bad_mod"]})["ok"] is False
    assert handle_tool("estimate_training_vram", {"base_params_b": 7, "num_layers": 4, "hidden_dim": 64, "rank": 8, "optimizer": "lion"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "calc_lora_params", "--args", json.dumps({"base_params_b": 7, "num_layers": 32, "hidden_dim": 4096, "rank": 8})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["trainable_params"] > 0
    assert main(["--tool", "calc_lora_params", "--args", "{bad"]) == 1
