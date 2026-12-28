"""Unit tests for make-task-bridge."""

from __future__ import annotations

import json
import pytest

from src.make_task_bridge import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_makefile,
    check_var_references,
    extract_target_graph,
    handle_tool_call,
    main,
    render_phony_help,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-make-task-bridge"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_makefile",
        "extract_target_graph",
        "check_var_references",
        "render_phony_help",
    }


def test_audit_makefile_clean() -> None:
    mk = (
        ".PHONY: test help\n"
        "PY := python3\n"
        "test: ## Run tests\n"
        "\t$(PY) -m pytest -q\n"
        "help: ## Show help\n"
        "\t@printf 'test\\n'\n"
    )
    res = audit_makefile(mk)
    assert res["valid"] is True
    assert res["portability_score"] == 100


def test_audit_makefile_detects_all_issues() -> None:
    mk = (
        "test: \r\n"
        "    sed -i 's/a/b/' file.txt\r\n"
        "    echo $(MISSING_VAR)\r\n"
        f"\tls dir{BS}file\r\n"
        "test: \r\n"
        "\tgrep -P 'foo' bar\r\n"
    )
    res = audit_makefile(mk)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "CRLF_LINE_ENDINGS",
        "SPACE_INDENTED_RECIPE",
        "MISSING_PHONY",
        "DUPLICATE_TARGET",
        "MISSING_HELP_TARGET",
        "UNDEFINED_VARIABLE",
        "BACKSLASH_IN_RECIPE",
        "NON_PORTABLE_SED_INPLACE",
        "NON_PORTABLE_GREP_PCRE",
    } <= codes


def test_extract_target_graph_and_missing_deps() -> None:
    mk = (
        ".PHONY: all test\n"
        "all: test lint ## Run pipeline\n"
        "test: \n"
        "\tpython3 -m pytest\n"
    )
    res = extract_target_graph(mk)
    assert res["target_count"] == 2
    assert res["phony_count"] == 2
    assert res["missing_deps"] == [{"target": "all", "missing_dep": "lint"}]


def test_check_var_references_respects_known_env() -> None:
    mk = "PY := python3\nUNUSED := 1\ntest: \n\t$(PY) $(CI_FLAG) $(UNDEF)\n"
    res = check_var_references(mk, known_env_vars=["CI_FLAG"])
    assert res["clean"] is False
    assert [u["name"] for u in res["undefined_vars"]] == ["UNDEF"]
    assert [u["name"] for u in res["unused_vars"]] == ["UNUSED"]


def test_render_phony_help_outputs_tabs_and_phony() -> None:
    mk = "build: ## Build app\n\t@echo build\ntest: ## Test app\n\t@echo test\n"
    res = render_phony_help(mk)
    assert "build" in res["phony_targets"]
    assert "test" in res["phony_targets"]
    assert "help" in res["phony_targets"]
    assert "\t@printf" in res["snippet"]


def test_audit_makefile_builtins_allowed() -> None:
    mk = ".PHONY: info help\ninfo: \n\t@echo $(CURDIR) $(SHELL)\nhelp: \n\t@echo ok\n"
    res = audit_makefile(mk)
    assert res["valid"] is True
    assert not any(f["code"] == "UNDEFINED_VARIABLE" for f in res["findings"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_target_graph", {"content": "all: \n\t@echo ok\n"})
    assert res["target_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
