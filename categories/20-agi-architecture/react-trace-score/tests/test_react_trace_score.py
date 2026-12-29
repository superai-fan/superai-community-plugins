"""Unit tests for react-trace-score plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_grounding,
    compare_trace_batch,
    grade_react_trace,
    handle_tool_call,
    parse_react_text,
)
from src.react_trace_score import main


def _good_steps() -> list[dict]:
    return [
        {"thought": "Check quarterly revenue.", "action": "query_metrics", "args": {"metric": "rev"}, "observation": "Quarterly revenue reached 42 million USD."},
        {"thought": "Verify YoY growth rate.", "action": "query_growth", "args": {"metric": "rev"}, "observation": "Year over year growth is 18%."},
    ]


def _bad_steps() -> list[dict]:
    return [
        {"thought": "", "action": "imaginary_tool", "args": {"x": 1}, "observation": ""},
        {"thought": "Retry same call.", "action": "imaginary_tool", "args": {"x": 1}, "observation": "No data."},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-react-trace-score"
    assert {t["name"] for t in TOOL_SPEC} == {
        "grade_react_trace",
        "check_grounding",
        "parse_react_text",
        "compare_trace_batch",
    }


def test_grade_good_trace_gets_grade_a():
    res = grade_react_trace(
        steps=_good_steps(),
        final_answer="Quarterly revenue reached 42 million USD with 18% growth.",
        allowed_tools=["query_metrics", "query_growth"],
        optimal_steps=2,
    )
    assert res["grade"] == "A"
    assert res["overall_score"] >= 90
    assert res["hallucinated_tools"] == []
    assert res["duplicate_call_count"] == 0


def test_grade_bad_trace_flags_hallucination_duplicates_and_unverified():
    res = grade_react_trace(
        steps=_bad_steps(),
        final_answer="Profit jumped to 99 million USD.",
        allowed_tools=["query_metrics"],
        optimal_steps=1,
    )
    codes = {i["code"] for i in res["issues"]}
    assert "HALLUCINATED_TOOL" in codes
    assert "DUPLICATE_ACTION" in codes
    assert "MISSING_OBSERVATION" in codes
    assert "UNVERIFIED_NUMBERS" in codes
    assert res["overall_score"] < 50


def test_check_grounding_numbers_and_terms():
    g = check_grounding("Latency dropped to 120 ms while error rate stayed 0.5%.", ["Observed latency: 120 ms; revenue: 50."])
    assert "120" in g["numbers_supported"]
    assert "0.5%" in g["numbers_unsupported"]
    assert 0.0 < g["grounding_score"] < 1.0


def test_parse_react_text():
    raw = (
        "Thought: Look up status\n"
        'Action: get_status({"service":"billing"})\n'
        "Observation: Service billing is healthy at 99.9%.\n"
        "Final Answer: Billing is healthy at 99.9%.\n"
    )
    parsed = parse_react_text(raw)
    assert parsed["step_count"] == 1
    assert parsed["steps"][0]["action"] == "get_status"
    assert parsed["steps"][0]["args"] == {"service": "billing"}
    assert "99.9%" in parsed["final_answer"]


def test_compare_trace_batch_ranking():
    batch = compare_trace_batch(
        traces=[
            {"id": "weak", "steps": _bad_steps(), "final_answer": "99 million"},
            {"id": "strong", "steps": _good_steps(), "final_answer": "Revenue 42 million, growth 18%."},
        ],
        allowed_tools=["query_metrics", "query_growth"],
    )
    assert batch["best_trace"] == "strong"
    assert batch["trace_count"] == 2


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        grade_react_trace([])
    res = handle_tool_call("check_grounding", {"final_answer": "ok 5", "observations": ["found 5"]})
    assert res["grounding_score"] == 1.0


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"text": "Thought: check\nAction: ping\nObservation: pong\nFinal Answer: pong"})
    assert main(["--tool", "parse_react_text", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["step_count"] == 1
