"""Unit tests for repo_relpath_qa."""

from __future__ import annotations

import json
import pytest

from src.repo_relpath_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_repo_refs,
    find_orphan_files,
    handle_tool_call,
    main,
    resolve_relative_ref,
    suggest_ref_fixes,
)

BS = chr(92)


def test_resolve_relative_ref_normal_and_escape() -> None:
    ok = resolve_relative_ref("docs/sub/guide.md", "../img/logo.png#top")
    assert ok["resolved"] == "docs/img/logo.png"
    assert ok["escaped_root"] is False
    esc = resolve_relative_ref("docs/guide.md", "../../secret.txt")
    assert esc["escaped_root"] is True


def test_audit_repo_refs_clean_bundle() -> None:
    res = audit_repo_refs(
        repo_files=["docs/guide.md", "src/app.py", "assets/logo.png"],
        refs=[
            {"source": "docs/guide.md", "target": "../src/app.py"},
            {"source": "docs/guide.md", "target": "../assets/logo.png"},
        ],
    )
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["valid_target_count"] == 2


def test_audit_repo_refs_flags_broken_case_escape_abs_bs() -> None:
    bs_tgt = f"..{BS}src{BS}app.py"
    res = audit_repo_refs(
        repo_files=["docs/guide.md", "src/app.py"],
        refs=[
            {"source": "docs/guide.md", "target": "../src/App.py"},
            {"source": "docs/guide.md", "target": "../src/missing.py"},
            {"source": "docs/guide.md", "target": "../../outside.txt"},
            {"source": "docs/guide.md", "target": "/abs/file.txt"},
            {"source": "docs/guide.md", "target": bs_tgt},
        ],
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "CASE_DRIFT_REF" in codes
    assert "BROKEN_REL_REF" in codes
    assert "ROOT_ESCAPE_REF" in codes
    assert "ABSOLUTE_PATH_REF" in codes
    assert "BACKSLASH_IN_REF" in codes


def test_find_orphan_files_with_ignore_prefix() -> None:
    res = find_orphan_files(
        repo_files=["docs/index.md", "docs/used.md", "docs/unused.md", "tests/test_a.py"],
        refs=[{"source": "docs/index.md", "target": "used.md"}],
        ignore_prefixes=["tests/"],
    )
    assert res["orphans"] == ["docs/index.md", "docs/unused.md"]


def test_suggest_ref_fixes_for_case_and_backslash() -> None:
    bs_tgt = f"src{BS}Main.py"
    out = suggest_ref_fixes(
        repo_files=["docs/guide.md", "src/Main.py"],
        refs=[
            {"source": "docs/guide.md", "target": "../src/main.py"},
            {"source": "README.md", "target": bs_tgt},
        ],
    )
    assert out["suggestion_count"] == 2
    assert out["suggestions"][0]["suggested_target"] == "../src/Main.py"
    assert out["suggestions"][1]["suggested_target"] == "src/Main.py"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        resolve_relative_ref("", "a.md")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_dispatch() -> None:
    res = handle_tool_call("resolve_relative_ref", {"source": "a/b.md", "target": "./c.md"})
    assert res["resolved"] == "a/c.md"


def test_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-repo-relpath-qa"
    assert len(TOOL_SPEC) == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
