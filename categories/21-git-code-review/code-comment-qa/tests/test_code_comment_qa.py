"""Unit tests for code_comment_qa."""

from __future__ import annotations

import json
import pytest

from src.code_comment_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_todo_markers,
    detect_commented_out_code,
    handle_tool_call,
    main,
    measure_comment_ratio,
    render_comment_qa_report,
)

SAMPLE_SRC = """# Initialize configuration
# TODO(alice): wire retry policy
# FIXME: remove workaround (#42)
# def old_helper(value):
# return value + 1
# type: ignore
x = "# TODO: string literal is ignored"
y = 1
"""


def test_audit_todo_markers_ignores_strings_and_flags_orphans() -> None:
    res = audit_todo_markers(SAMPLE_SRC, require_ticket=True)
    assert res["total_markers"] == 2
    assert res["orphan_count"] == 1
    assert res["tag_counts"]["TODO"] == 1
    assert res["tag_counts"]["FIXME"] == 1
    assert res["markers"][0]["owner"] == "alice"


def test_detect_commented_out_code_skips_pragmas() -> None:
    res = detect_commented_out_code(SAMPLE_SRC)
    assert res["hit_count"] == 2
    texts = [h["text"] for h in res["commented_code"]]
    assert any("def old_helper" in t for t in texts)
    assert not any("type: ignore" in t for t in texts)


def test_measure_comment_ratio_statuses() -> None:
    res = measure_comment_ratio(SAMPLE_SRC)
    assert res["comment_lines"] == 6
    assert res["code_lines"] == 2
    assert res["status"] == "sample_too_small"

    big_code = "\n".join([f"v_{i} = {i}" for i in range(20)] + ["# Note 1", "# Note 2"])
    res_big = measure_comment_ratio(big_code)
    assert res_big["status"] == "healthy"


def test_render_comment_qa_report_attention_and_pass() -> None:
    att = render_comment_qa_report(SAMPLE_SRC, filename="sample.py")
    assert att["passed"] is False
    assert "ATTENTION" in att["markdown"]
    assert "[ORPHAN]" in att["markdown"]

    ok = render_comment_qa_report("# Tracked TODO (#99)\nval = 1\n", filename="ok.py")
    assert ok["passed"] is True
    assert "PASS" in ok["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_todo_markers("   ")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_todo_without_require_ticket() -> None:
    res = audit_todo_markers("# TODO: later\nval = 1\n", require_ticket=False)
    assert res["orphan_count"] == 0


def test_empty_comments_clean() -> None:
    res = detect_commented_out_code("def run():\n    return 1\n")
    assert res["hit_count"] == 0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-code-comment-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_todo_markers", {"source": SAMPLE_SRC})
    assert out["total_markers"] == 2

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
