"""Tests for superai-beam-search-sim."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-beam-search-sim"
    assert manifest["slug"] == "beam-search-sim"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/beam-search-sim"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_apply_sampling_filters_top_k_and_min_p() -> None:
    res = handle_tool(
        "apply_sampling_filters",
        {"logits": [4.0, 2.0, 0.5, -2.0], "vocab": ["a", "b", "c", "d"], "top_k": 2, "temperature": 1.0},
    )
    assert res["ok"] is True
    assert res["result"]["kept_count"] == 2
    assert res["result"]["candidates"][0]["token"] == "a"

    min_p_res = handle_tool(
        "apply_sampling_filters",
        {"logits": [5.0, 1.0, 0.0], "min_p": 0.1},
    )
    assert min_p_res["ok"] is True
    assert min_p_res["result"]["kept_count"] == 1


def test_apply_sampling_filters_repetition_penalty() -> None:
    res = handle_tool(
        "apply_sampling_filters",
        {"logits": [2.2, 2.0], "vocab": ["rep", "new"], "repetition_penalty": 2.0, "seen_ids": [0]},
    )
    assert res["ok"] is True
    assert res["result"]["candidates"][0]["token"] == "new"


def test_decode_greedy_and_eos() -> None:
    res = handle_tool(
        "decode_greedy",
        {"vocab": ["hi", "there", "EOS"], "logit_steps": [[3.0, 1.0, 0.0], [0.0, 0.1, 4.0], [5.0, 0.0, 0.0]], "eos_id": 2},
    )
    assert res["ok"] is True
    assert res["result"]["tokens"] == ["hi", "EOS"]
    assert res["result"]["token_ids"] == [0, 2]


def test_decode_beam_search_and_compare() -> None:
    steps = [
        [2.0, 1.9, -1.0],
        [0.0, 0.2, 4.0],
        [0.1, 3.5, 0.0],
    ]
    res = handle_tool("decode_beam_search", {"vocab": ["x", "y", "z"], "logit_steps": steps, "beam_width": 2})
    assert res["ok"] is True
    assert len(res["result"]["beams"]) == 2
    assert res["result"]["best"]["tokens"] == ["x", "z", "y"]

    cmp_res = handle_tool("compare_decoders", {"vocab": ["x", "y", "z"], "logit_steps": steps, "beam_width": 2, "seed": 7})
    assert cmp_res["ok"] is True
    assert cmp_res["result"]["beam_beats_greedy"] is True
    assert len(cmp_res["result"]["sampled"]["tokens"]) == 3


def test_compare_decoders_deterministic_seed() -> None:
    steps = [[1.0, 1.1, 0.9], [0.8, 1.2, 1.0]]
    r1 = handle_tool("compare_decoders", {"logit_steps": steps, "seed": 123})
    r2 = handle_tool("compare_decoders", {"logit_steps": steps, "seed": 123})
    assert r1["result"]["sampled"] == r2["result"]["sampled"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("apply_sampling_filters", {"logits": []})["ok"] is False
    assert handle_tool("apply_sampling_filters", {"logits": [1.0, 2.0], "temperature": 0})["ok"] is False
    assert handle_tool("decode_beam_search", {"logit_steps": [[1.0, 2.0]], "beam_width": 0})["ok"] is False
    assert handle_tool("decode_greedy", {"logit_steps": [[1.0, 2.0], [1.0]]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "decode_greedy", "--args", json.dumps({"logit_steps": [[2.0, 0.1], [0.1, 3.0]]})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["token_ids"] == [0, 1]
    assert main(["--tool", "decode_greedy", "--args", "{bad"]) == 1
