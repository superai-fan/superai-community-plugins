"""Tests for superai-grpo-reward-calc."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-grpo-reward-calc"
    assert manifest["slug"] == "grpo-reward-calc"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/grpo-reward-calc"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_calc_group_advantages_normalized_and_degenerate() -> None:
    res = handle_tool("calc_group_advantages", {"rewards": [0.0, 1.0, 0.0, 1.0]})
    assert res["ok"] is True
    assert res["result"]["degenerate"] is False
    assert abs(sum(res["result"]["advantages"])) < 1e-4

    deg = handle_tool("calc_group_advantages", {"rewards": [1.0, 1.0, 1.0]})
    assert deg["ok"] is True
    assert deg["result"]["degenerate"] is True
    assert deg["result"]["advantages"] == [0.0, 0.0, 0.0]


def test_dr_grpo_unscaled_centering() -> None:
    res = handle_tool("calc_group_advantages", {"rewards": [0.0, 2.0], "scale_by_std": False})
    assert res["ok"] is True
    assert res["result"]["advantages"] == [-1.0, 1.0]


def test_calc_grpo_loss_and_clipping() -> None:
    res = handle_tool(
        "calc_grpo_loss",
        {
            "rewards": [0.0, 1.0, 0.2, 0.8],
            "log_ratio": [0.0, 0.5, -0.4, 0.1],
            "ref_log_ratio": [0.1, 0.2, -0.1, 0.05],
            "clip_eps": 0.2,
            "kl_beta": 0.04,
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["clip_fraction"] == 0.5
    assert body["mean_kl_k3"] >= 0.0
    assert body["kl_penalty"] > 0.0


def test_detect_reward_hacking_flags_inflation_and_degenerate() -> None:
    rollouts = [
        {"id": "r1", "group_id": "g1", "reward": 0.1, "length": 100},
        {"id": "r2", "group_id": "g1", "reward": 0.9, "length": 900},
        {"id": "r3", "group_id": "g1", "reward": 0.8, "length": 800},
        {"id": "r4", "group_id": "g2", "reward": 1.0, "length": 1000},
        {"id": "r5", "group_id": "g2", "reward": 1.0, "length": 950},
    ]
    res = handle_tool("detect_reward_hacking", {"rollouts": rollouts})
    assert res["ok"] is True
    body = res["result"]
    assert "length_reward_correlation" in body["flags"]
    assert "degenerate_groups" in body["flags"]
    assert body["hacking_risk"] == "high"


def test_sweep_kl_coeff() -> None:
    res = handle_tool(
        "sweep_kl_coeff",
        {
            "rewards": [0.0, 1.0],
            "log_ratio": [0.05, 0.05],
            "ref_log_ratio": [0.5, 0.5],
            "betas": [0.0, 0.1, 2.0],
        },
    )
    assert res["ok"] is True
    assert res["result"]["sweep_count"] == 3
    assert res["result"]["rows"][2]["kl_penalty"] > res["result"]["rows"][1]["kl_penalty"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("calc_group_advantages", {"rewards": []})["ok"] is False
    assert handle_tool("calc_grpo_loss", {"rewards": [1.0], "log_ratio": [0.1, 0.2], "ref_log_ratio": [0.0]})["ok"] is False
    assert handle_tool("calc_grpo_loss", {"rewards": [1.0], "log_ratio": [0.0], "ref_log_ratio": [0.0], "clip_eps": 1.5})["ok"] is False
    assert handle_tool("detect_reward_hacking", {"rollouts": [{"reward": 1.0}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "calc_group_advantages", "--args", json.dumps({"rewards": [0.0, 1.0]})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["advantages"] == [-1.0, 1.0]
    assert main(["--tool", "calc_group_advantages", "--args", "{bad"]) == 1
