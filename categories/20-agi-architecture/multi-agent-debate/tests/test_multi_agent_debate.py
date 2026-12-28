"""Tests for multi-agent-debate plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import multi_agent_debate as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-multi-agent-debate"
    assert manifest["slug"] == "multi-agent-debate"
    assert manifest["category"] == "AGI 架构探索"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_run_debate_verdict_and_graph() -> None:
    res = mod.handle_tool("run_debate", {
        "topic": "Enable semantic caching",
        "rounds": [
            {
                "round": 1,
                "role": "proponent",
                "statement": "First, benchmark data shows 40% lower latency. Therefore semantic caching saves budget.",
                "claims": [{"id": "P1", "text": "Cuts latency by 40%"}],
            },
            {
                "round": 1,
                "role": "opponent",
                "statement": "Cache can be stale.",
                "claims": [{"id": "O1", "text": "Risk of stale data", "rebuts": ["P1"]}],
            },
            {
                "round": 1,
                "role": "critic",
                "statement": "Need eviction policy details.",
            },
        ],
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["verdict"]["winner"] == "proponent"
    assert data["claim_graph"]["valid"] is True
    assert "O1" in data["claim_graph"]["unrebutted_claims"]
    assert len(data["critic_notes"]) == 1


def test_build_claim_graph_detects_cycle_and_dangling() -> None:
    res = mod.handle_tool("build_claim_graph", {
        "claims": [
            {"id": "A", "role": "proponent", "text": "Claim A", "rebuts": ["B", "MISSING"]},
            {"id": "B", "role": "opponent", "text": "Claim B", "rebuts": ["A"]},
        ]
    })
    assert res["ok"] is True
    graph = res["result"]
    assert graph["valid"] is False
    assert len(graph["cycles"]) == 1
    assert graph["dangling_refs"] == [{"from": "A", "relation": "rebuts", "target": "MISSING"}]


def test_callback_session_runner() -> None:
    out = mod.run_debate_session(
        topic="Zero-trust sandboxes",
        proponent_fn=lambda t, r, h: f"Round {r}: Evidence study shows 90% fewer leaks. Therefore adopt {t}.",
        opponent_fn=lambda t, r, h: f"Round {r}: However, overhead exists.",
        critic_fn=lambda t, r, h: f"Round {r}: Measure startup cost.",
        num_rounds=2,
    )
    assert out["turns_processed"] == 6
    assert out["verdict"]["winner"] in ("proponent", "opponent", "tie")


def test_score_debate_verdict_tie_and_weights() -> None:
    stmt = "First, evidence shows 25% improvement. Therefore we should proceed carefully."
    res = mod.handle_tool("score_debate_verdict", {
        "topic": "Tie check",
        "proponent_statements": [stmt],
        "opponent_statements": [stmt],
        "tie_threshold": 0.1,
    })
    assert res["ok"] is True
    assert res["result"]["verdict"]["winner"] == "tie"


def test_error_handling_and_unknown_tool() -> None:
    assert mod.handle_tool("missing_tool", {})["ok"] is False
    assert mod.handle_tool("run_debate", {"topic": "", "rounds": []})["ok"] is False
    assert mod.handle_tool("score_debate_verdict", {
        "proponent_statements": ["a"],
        "opponent_statements": ["b"],
        "rubric_weights": {"clarity": 0, "evidence": 0, "coherence": 0, "rebuttal_strength": 0},
    })["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool", "build_claim_graph",
        "--args", json.dumps({"claims": [{"id": "C1", "role": "proponent", "text": "ok"}]}),
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["result"]["node_count"] == 1
