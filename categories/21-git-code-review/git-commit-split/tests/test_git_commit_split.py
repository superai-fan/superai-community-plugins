"""Unit tests for git_commit_split."""

from __future__ import annotations

import json
import pytest

from src.git_commit_split import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_mixed_concerns,
    extract_commit_hunks,
    handle_tool_call,
    main,
    plan_atomic_commits,
    render_split_plan_md,
)

MIXED_DIFF = "\n".join(
    [
        "diff --git a/config/app.yaml b/config/app.yaml",
        "@@ -1,1 +1,2 @@",
        " mode: prod",
        "+timeout: 30",
        "diff --git a/src/billing/calc.py b/src/billing/calc.py",
        "@@ -1,1 +1,2 @@",
        " def tax():",
        "+    return 0.1",
        "diff --git a/tests/test_calc.py b/tests/test_calc.py",
        "@@ -1,1 +1,2 @@",
        " def test_tax():",
        "+    assert True",
        "diff --git a/README.md b/README.md",
        "@@ -1,1 +1,2 @@",
        " # App",
        "+Docs update",
    ]
)


def test_extract_commit_hunks_tags_roles() -> None:
    res = extract_commit_hunks(MIXED_DIFF)
    assert res["hunk_count"] == 4
    assert res["file_count"] == 4
    roles = {h["role"] for h in res["hunks"]}
    assert roles == {"config", "core", "test", "docs"}


def test_detect_mixed_concerns_true() -> None:
    res = detect_mixed_concerns(MIXED_DIFF)
    assert res["is_mixed"] is True
    assert res["role_count"] == 4
    assert res["recommended_split_count"] == 4


def test_detect_single_concern_false() -> None:
    single = "diff --git a/README.md b/README.md\n@@ -1 +1,2 @@\n # A\n+B\n"
    res = detect_mixed_concerns(single)
    assert res["is_mixed"] is False
    assert res["role_count"] == 1


def test_plan_atomic_commits_order_and_messages() -> None:
    res = plan_atomic_commits(MIXED_DIFF)
    assert res["commit_count"] == 4
    roles_order = [c["role"] for c in res["commits"]]
    assert roles_order == ["config", "core", "test", "docs"]
    assert res["commits"][1]["suggested_message"].startswith("feat(billing):")
    assert "git add" in res["commits"][0]["stage_command"]


def test_render_split_plan_md() -> None:
    rep = render_split_plan_md(MIXED_DIFF)
    assert "## Atomic Commit Split Plan" in rep["markdown"]
    assert "feat(billing):" in rep["markdown"]
    assert "git add README.md" in rep["markdown"]


def test_whitespace_style_role() -> None:
    style_diff = "diff --git a/src/a.py b/src/a.py\n@@ -1 +1 @@\n-x=1+2\n+x = 1 + 2\n"
    res = extract_commit_hunks(style_diff)
    assert res["hunks"][0]["role"] == "style"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_commit_hunks("   ")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-commit-split"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("plan_atomic_commits", {"diff_text": MIXED_DIFF})
    assert out["commit_count"] == 4

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
