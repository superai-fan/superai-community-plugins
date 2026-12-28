"""Unit tests for win_wsl_line_len."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_line_len import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_repo_path_lengths,
    compute_checkout_budget,
    handle_tool_call,
    main,
    rank_longest_paths,
    suggest_path_shortening,
)


def test_audit_repo_path_lengths_clean() -> None:
    res = audit_repo_path_lengths(["src/app.py", "tests/test_app.py"], checkout_prefix_len=30)
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_repo_path_lengths_flags_overflow_depth_and_segment() -> None:
    too_long_seg = "a" * 260 + ".txt"
    deep_path = "/".join(f"d{i}" for i in range(10)) + "/file.py"
    near_limit = "x" * 190 + ".py"
    res = audit_repo_path_lengths(
        [too_long_seg, deep_path, near_limit],
        checkout_prefix_len=40,
        max_path=260,
        max_depth=8,
        warn_margin=40,
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "MAX_PATH_EXCEEDED" in codes
    assert "SEGMENT_BYTE_LIMIT" in codes
    assert "DEEP_TREE_NESTING" in codes
    assert "MAX_PATH_HEADROOM_LOW" in codes


def test_compute_checkout_budget() -> None:
    ok = compute_checkout_budget(["src/a.py", "packages/core/mod.py"], max_path=260)
    assert ok["status"] == "pass"
    assert ok["max_checkout_prefix_len"] == 239
    over = compute_checkout_budget(["x" * 270], max_path=260)
    assert over["status"] == "fail"
    assert over["negative_deficit"] == 11


def test_rank_longest_paths() -> None:
    res = rank_longest_paths(["a/b.py", "one/two/three/four.py", "z.py"], top_n=2, checkout_prefix_len=20)
    assert res["top_n"] == 2
    assert res["items"][0]["path"] == "one/two/three/four.py"
    assert res["items"][0]["full_len"] == 42


def test_suggest_path_shortening() -> None:
    long_p = "packages/application/components/navigation/HeaderComponent.tsx"
    out = suggest_path_shortening([long_p, "short.py"], max_rel_len=40)
    assert out["suggestion_count"] == 1
    assert out["suggestions"][0]["suggested"] == "pkg/app/cmp/nav/HeaderComponent.tsx"
    assert out["suggestions"][0]["saved_chars"] > 10


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="limits"):
        audit_repo_path_lengths(["a.py"], max_path=0)
    with pytest.raises(ValueError, match="top_n"):
        rank_longest_paths(["a.py"], top_n=0)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("compute_checkout_budget", {"paths": ["a/b.py"]})
    assert out["longest_path"] == "a/b.py"


def test_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-win-wsl-line-len"
    assert len(TOOL_SPEC) == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
