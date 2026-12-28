"""Unit tests for git_submodule_qa."""

from __future__ import annotations

import json
import pytest

from src.git_submodule_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_submodule_hygiene,
    handle_tool_call,
    main,
    parse_gitmodules,
    render_submodule_report,
    verify_commit_pins,
)

GOOD_GM = """[submodule "vendor/alpha"]
\tpath = vendor/alpha
\turl = https://git.example.test/org/alpha.git
\tshallow = true
"""

BAD_GM = """[submodule "vendor/insecure"]
\tpath = a/b/c/d/e/insecure
\turl = http://git.example.test/org/insecure.git
\tbranch = main
[submodule "vendor/dup"]
\tpath = ../escape
\turl = git://git.example.test/org/dup.git
"""

SHA_40 = "0123456789abcdef0123456789abcdef01234567"


def test_parse_gitmodules() -> None:
    res = parse_gitmodules(GOOD_GM)
    assert res["submodule_count"] == 1
    sub = res["submodules"][0]
    assert sub["name"] == "vendor/alpha"
    assert sub["shallow"] is True


def test_audit_submodule_hygiene_good() -> None:
    res = audit_submodule_hygiene(GOOD_GM)
    assert res["passed"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 0


def test_audit_submodule_hygiene_flags_bad_entries() -> None:
    res = audit_submodule_hygiene(BAD_GM, max_path_depth=4)
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert "insecure_transport" in rules
    assert "deep_nesting" in rules
    assert "floating_branch_tracking" in rules
    assert "unsafe_path" in rules


def test_verify_commit_pins() -> None:
    ok = verify_commit_pins(GOOD_GM, {"vendor/alpha": SHA_40})
    assert ok["all_pinned"] is True
    assert ok["pinned_count"] == 1

    bad = verify_commit_pins(GOOD_GM, {"vendor/alpha": "main"})
    assert bad["all_pinned"] is False
    assert bad["unpinned_count"] == 1


def test_render_submodule_report_pass_and_fail() -> None:
    ok = render_submodule_report(GOOD_GM, pinned_shas={"vendor/alpha": SHA_40})
    assert ok["passed"] is True
    assert "PASS" in ok["markdown"]

    fail = render_submodule_report(BAD_GM, pinned_shas={})
    assert fail["passed"] is False
    assert "FAIL" in fail["markdown"]
    assert "Unpinned Submodules" in fail["markdown"]


def test_empty_gitmodules() -> None:
    res = audit_submodule_hygiene("")
    assert res["submodule_count"] == 0
    assert res["passed"] is True


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        parse_gitmodules(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        verify_commit_pins(GOOD_GM, "not-a-dict")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-submodule-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("parse_gitmodules", {"gitmodules_text": GOOD_GM})
    assert out["submodule_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
