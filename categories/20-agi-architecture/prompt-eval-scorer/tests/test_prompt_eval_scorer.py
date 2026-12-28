"""Tests for prompt-eval-scorer plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import prompt_eval_scorer as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-prompt-eval-scorer"
    assert manifest["slug"] == "prompt-eval-scorer"
    assert manifest["category"] == "AGI 架构探索"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_all_grader_types() -> None:
    res = mod.handle_tool("evaluate_outputs", {
        "cases": [
            {
                "id": "c1",
                "output": "Alpha 42 summary is clean",
                "expected": "Alpha 42 summary is clean",
                "graders": [
                    {"type": "exact"},
                    {"type": "regex", "pattern": r"\b42\b"},
                    {"type": "keywords", "keywords": ["alpha", "summary"]},
                    {"type": "rubric", "criteria": [{"weight": 2, "terms": ["clean"]}]},
                    {"type": "length", "min_chars": 5, "max_chars": 50},
                    {"type": "toxicity"},
                ],
            },
            {
                "id": "c2",
                "output": json.dumps({"answer": "ok", "score": 9}),
                "graders": [
                    {
                        "type": "json_schema",
                        "schema": {
                            "type": "object",
                            "required": ["answer", "score"],
                            "properties": {
                                "answer": {"type": "string"},
                                "score": {"type": "integer", "minimum": 1, "maximum": 10},
                            },
                        },
                    }
                ],
            },
        ],
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["pass_rate"] == 1.0
    assert out["mean_score"] == 1.0


def test_toxicity_and_schema_failure() -> None:
    res = mod.handle_tool("evaluate_outputs", {
        "cases": [
            {
                "id": "tox",
                "output": "You idiot, wrong output",
                "graders": [{"type": "toxicity"}, {"type": "keywords", "keywords": ["wrong"]}],
            },
            {
                "id": "badjson",
                "output": "{broken",
                "graders": [{"type": "json_schema", "schema": {"type": "object"}}],
            },
        ],
        "pass_threshold": 0.9,
    })
    assert res["ok"] is True
    assert res["result"]["passed_cases"] == 0
    assert res["result"]["cases"][0]["graders"][0]["score"] == 0.0


def test_ab_matrix_picks_winner() -> None:
    res = mod.handle_tool("run_ab_matrix", {
        "cases": [
            {
                "id": "q1",
                "graders": [{"type": "keywords", "keywords": ["python", "stdlib"]}],
                "outputs": {
                    "prompt_a": "Use python only",
                    "prompt_b": "Use python stdlib cleanly",
                },
            },
            {
                "id": "q2",
                "graders": [{"type": "regex", "pattern": r"MIT"}],
                "outputs": {
                    "prompt_a": "Apache license",
                    "prompt_b": "MIT license",
                },
            },
        ],
    })
    assert res["ok"] is True
    assert res["result"]["winner"] == "prompt_b"
    assert res["result"]["score_margin"] > 0


def test_compute_pass_at_k_math() -> None:
    res = mod.handle_tool("compute_pass_at_k", {
        "tasks": [
            {"id": "t1", "n": 4, "c": 2},
            {"id": "t2", "n": 4, "c": 4},
        ],
        "k_values": [1, 2],
    })
    assert res["ok"] is True
    agg = res["result"]["aggregate"]
    assert agg["pass@1"] == 0.75
    assert agg["pass@2"] == round(((1 - 1 / 6) + 1.0) / 2, 4)


def test_error_handling_and_unknown_tool() -> None:
    assert mod.handle_tool("nope", {})["ok"] is False
    assert mod.handle_tool("evaluate_outputs", {"cases": []})["ok"] is False
    assert mod.handle_tool("compute_pass_at_k", {"tasks": [{"n": 2, "c": 5}], "k_values": [1]})["ok"] is False
    assert mod.handle_tool("evaluate_outputs", {
        "cases": [{"output": "x", "graders": [{"type": "unknown_grader"}]}]
    })["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool", "compute_pass_at_k",
        "--args", json.dumps({"tasks": [{"n": 5, "c": 5}], "k_values": [1]}),
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["aggregate"]["pass@1"] == 1.0
