"""Tests for self-reflect-loop plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import self_reflect_loop as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-self-reflect-loop"
    assert manifest["slug"] == "self-reflect-loop"
    assert manifest["category"] == "AGI 架构探索"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_reflection_loop_passes_rubric() -> None:
    res = mod.handle_tool("run_reflection_loop", {
        "initial_draft": "Short draft.",
        "rubric": {
            "required_terms": ["latency", "security"],
            "forbidden_terms": ["TODO"],
            "require_heading": True,
            "require_list": True,
        },
        "revisions": [
            {"critique": "Add heading and terms", "draft": "# Summary\nlatency review with TODO"},
            {"critique": "Remove TODO and add list", "draft": "# Summary\n- latency target met\n- security verified"},
        ],
        "pass_threshold": 0.95,
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["stop_reason"] == "rubric_passed"
    assert out["iterations_run"] == 2
    assert out["final_passed"] is True
    assert out["history"][2]["diff"]["lines_added"] >= 1


def test_plateau_detection() -> None:
    res = mod.handle_tool("run_reflection_loop", {
        "initial_draft": "alpha beta",
        "rubric": {"required_terms": ["gamma", "delta"], "min_words": 20},
        "revisions": [
            {"draft": "alpha beta one two"},
            {"draft": "alpha beta one two three"},
        ],
        "plateau_patience": 2,
        "min_delta": 0.05,
        "pass_threshold": 0.9,
    })
    assert res["ok"] is True
    assert res["result"]["stop_reason"] == "plateau_detected"


def test_max_steps_guard() -> None:
    res = mod.handle_tool("run_reflection_loop", {
        "initial_draft": "start",
        "rubric": {"required_terms": ["a", "b", "c"], "require_json": True},
        "revisions": [
            {"draft": "step one text"},
            {"draft": "step two text with a"},
            {"draft": "step three text with a b"},
        ],
        "max_steps": 1,
    })
    assert res["ok"] is True
    assert res["result"]["iterations_run"] == 1
    assert res["result"]["stop_reason"] == "max_steps_reached"


def test_callback_loop_and_diff_tool() -> None:
    out = mod.run_callback_loop(
        initial_draft="draft",
        rubric={"require_json": True},
        revise_fn=lambda d, fb, s: json.dumps({"status": "ok", "step": s}),
        max_steps=3,
    )
    assert out["final_passed"] is True
    diff = mod.handle_tool("compute_revision_diff", {"before": "a\nb", "after": "a\nc"})
    assert diff["ok"] is True
    assert diff["result"]["lines_added"] == 1
    assert diff["result"]["lines_removed"] == 1


def test_error_handling_and_unknown_tool() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("run_reflection_loop", {"initial_draft": "x", "max_steps": 0})["ok"] is False
    assert mod.handle_tool("run_reflection_loop", {"initial_draft": "x", "revisions": "bad"})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool", "evaluate_rubric_gate",
        "--args", json.dumps({"text": "# Plan\n- ok", "rubric": {"require_heading": True, "require_list": True}}),
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["passed"] is True
