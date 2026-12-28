"""Tests for model-eval-elo plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import model_eval_elo as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_MATCHES = [
    {"a": "alpha", "b": "beta", "winner": "a"},
    {"a": "alpha", "b": "beta", "winner": "a"},
    {"a": "alpha", "b": "beta", "winner": "draw"},
    {"a": "beta", "b": "gamma", "winner": "b"},
    {"a": "alpha", "b": "gamma", "winner": "a"},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-model-eval-elo"
    assert manifest["slug"] == "model-eval-elo"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/model-eval-elo"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_compute_leaderboard_bradley_terry() -> None:
    res = mod.compute_leaderboard(_MATCHES, method="bradley_terry", bootstrap_samples=80, seed=7)
    assert res["model_count"] == 3
    top = res["leaderboard"][0]
    assert top["model"] == "alpha"
    assert top["rank"] == 1
    assert top["ci_95"][0] <= top["ci_95"][1]


def test_compute_leaderboard_elo_reproducible() -> None:
    r1 = mod.compute_leaderboard(_MATCHES, method="elo", bootstrap_samples=50, seed=99)
    r2 = mod.compute_leaderboard(_MATCHES, method="elo", bootstrap_samples=50, seed=99)
    assert r1 == r2
    assert r1["leaderboard"][0]["model"] == "alpha"


def test_head_to_head_matrix() -> None:
    h2h = mod.head_to_head_matrix(_MATCHES)
    cell = h2h["matrix"]["alpha"]["beta"]
    assert cell["wins"] == 2
    assert cell["draws"] == 1
    assert cell["total"] == 3
    assert cell["win_rate"] > 0.8


def test_predict_win_probability() -> None:
    even = mod.predict_win_probability(1200, 1200)
    assert even["win_prob_a"] == 0.5
    strong = mod.predict_win_probability(1600, 1200)
    assert strong["win_prob_a"] > 0.9


def test_estimate_sample_size() -> None:
    small_gap = mod.estimate_sample_size(20, alpha=0.05, power=0.80)
    large_gap = mod.estimate_sample_size(100, alpha=0.05, power=0.80)
    assert small_gap["min_battles"] > large_gap["min_battles"] > 0


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("predict_win_probability", {"rating_a": 1300, "rating_b": 1200})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("compute_leaderboard", {"matches": []})["ok"] is False
    assert mod.handle_tool("estimate_sample_size", {"elo_delta": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"rating_a": 1400, "rating_b": 1200})
    assert mod.main(["--tool", "predict_win_probability", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["win_prob_a"] > 0.75
