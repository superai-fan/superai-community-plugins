"""Tests for superai-markov-chain-sim."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-markov-chain-sim"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/markov-chain-sim")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_validate_chain_properties() -> None:
    mat = [[0.9, 0.1], [0.5, 0.5]]
    res = handle_tool("validate_chain", {"matrix": mat, "states": ["sunny", "rainy"]})
    assert res["ok"] is True
    data = res["result"]
    assert data["is_irreducible"] is True
    assert data["is_absorbing_chain"] is False
    assert data["absorbing_states"] == []


def test_stationary_distribution_two_state() -> None:
    mat = [[0.9, 0.1], [0.5, 0.5]]
    res = handle_tool("stationary_distribution", {"matrix": mat, "states": ["A", "B"]})
    assert res["ok"] is True
    data = res["result"]
    assert data["converged"] is True
    assert data["stationary"][0] == pytest.approx(5.0 / 6.0, abs=1e-6)
    assert data["stationary"][1] == pytest.approx(1.0 / 6.0, abs=1e-6)


def test_n_step_transition_zero_and_two() -> None:
    mat = [[0.7, 0.3], [0.4, 0.6]]
    r0 = handle_tool("n_step_transition", {"matrix": mat, "steps": 0, "initial": [1.0, 0.0]})
    assert r0["ok"] is True
    assert r0["result"]["distribution"] == [1.0, 0.0]

    r2 = handle_tool("n_step_transition", {"matrix": mat, "steps": 2, "initial": [1.0, 0.0]})
    assert r2["ok"] is True
    # P^2[0][0] = 0.49 + 0.12 = 0.61
    assert r2["result"]["distribution"][0] == pytest.approx(0.61)
    assert r2["result"]["distribution"][1] == pytest.approx(0.39)


def test_absorbing_analysis_gamblers_ruin() -> None:
    # States: 0 (lose), 1, 2, 3 (win), fair coin p=0.5
    mat = [
        [1.0, 0.0, 0.0, 0.0],
        [0.5, 0.0, 0.5, 0.0],
        [0.0, 0.5, 0.0, 0.5],
        [0.0, 0.0, 0.0, 1.0],
    ]
    res = handle_tool("absorbing_analysis", {"matrix": mat, "states": ["S0", "S1", "S2", "S3"]})
    assert res["ok"] is True
    data = res["result"]
    assert data["expected_steps"]["S1"] == pytest.approx(2.0)
    assert data["expected_steps"]["S2"] == pytest.approx(2.0)
    assert data["absorption_probabilities"]["S1"]["S3"] == pytest.approx(1.0 / 3.0)
    assert data["absorption_probabilities"]["S2"]["S3"] == pytest.approx(2.0 / 3.0)


def test_simulate_trajectory_reproducible() -> None:
    mat = [[0.8, 0.2], [0.5, 0.5]]
    r1 = handle_tool("simulate_trajectory", {"matrix": mat, "steps": 30, "seed": 7})
    r2 = handle_tool("simulate_trajectory", {"matrix": mat, "steps": 30, "seed": 7})
    assert r1["ok"] and r2["ok"]
    assert r1["result"]["path"] == r2["result"]["path"]
    assert len(r1["result"]["path"]) == 31
    assert sum(r1["result"]["visit_counts"].values()) == 31


def test_validate_absorbing_flag() -> None:
    mat = [[1.0, 0.0], [0.4, 0.6]]
    res = handle_tool("validate_chain", {"matrix": mat, "states": ["done", "running"]})
    assert res["ok"] is True
    assert res["result"]["is_absorbing_chain"] is True
    assert res["result"]["absorbing_states"] == ["done"]
    assert res["result"]["is_irreducible"] is False


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("validate_chain", {"matrix": [[0.5, 0.2], [0.5, 0.5]]})["ok"] is False
    assert handle_tool("absorbing_analysis", {"matrix": [[0.5, 0.5], [0.5, 0.5]]})["ok"] is False
    assert handle_tool("n_step_transition", {"matrix": [[1.0]], "steps": -1})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "stationary_distribution", "--args", '{"matrix":[[0.5,0.5],[0.5,0.5]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["stationary"] == [0.5, 0.5]
    assert main(["--tool", "validate_chain", "--args", "{bad"]) == 1
