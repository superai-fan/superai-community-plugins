"""Tests for superai-automata-dfa-min."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-automata-dfa-min"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/automata-dfa-min")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_regex_to_min_dfa_reduces_states() -> None:
    res = handle_tool("regex_to_min_dfa", {"regex": "(a|b)*abb"})
    assert res["ok"] is True
    data = res["result"]
    assert data["min_dfa_states"] == 4
    assert data["dfa_states"] >= data["min_dfa_states"]


def test_test_strings_matching() -> None:
    res = handle_tool("test_strings", {"regex": "a(b|c)+d?", "strings": ["ab", "accd", "a", "abcx", "bd"]})
    assert res["ok"] is True
    verdicts = {r["input"]: r["accepted"] for r in res["result"]["results"]}
    assert verdicts == {"ab": True, "accd": True, "a": False, "abcx": False, "bd": False}


def test_check_equivalence_true() -> None:
    res = handle_tool("check_equivalence", {"regex_a": "(a|b)*", "regex_b": "(a*b*)*"})
    assert res["ok"] is True
    assert res["result"]["equivalent"] is True
    assert res["result"]["counterexample"] is None


def test_check_equivalence_false_with_counterexample() -> None:
    res = handle_tool("check_equivalence", {"regex_a": "a+", "regex_b": "a*"})
    assert res["ok"] is True
    assert res["result"]["equivalent"] is False
    assert res["result"]["counterexample"] == ""
    assert res["result"]["accepted_by_a"] is False
    assert res["result"]["accepted_by_b"] is True


def test_minimize_explicit_dfa() -> None:
    dfa = {
        "states": ["s0", "s1", "s2", "s3"],
        "alphabet": ["0", "1"],
        "start": "s0",
        "accept": ["s2", "s3"],
        "transitions": {
            "s0": {"0": "s1", "1": "s2"},
            "s1": {"0": "s1", "1": "s3"},
            "s2": {"0": "s2", "1": "s2"},
            "s3": {"0": "s3", "1": "s3"},
        },
    }
    res = handle_tool("minimize_dfa", dfa)
    assert res["ok"] is True
    assert res["result"]["minimized_states"] == 2
    assert res["result"]["states_saved"] == 2


def test_escaped_literals_in_regex() -> None:
    res = handle_tool("test_strings", {"regex": r"a\+b\*", "strings": ["a+b*", "aab", "a+"]})
    assert res["ok"] is True
    verdicts = {r["input"]: r["accepted"] for r in res["result"]["results"]}
    assert verdicts == {"a+b*": True, "aab": False, "a+": False}


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("regex_to_min_dfa", {"regex": "(a|b"})["ok"] is False
    assert handle_tool("regex_to_min_dfa", {"regex": "*a"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "check_equivalence", "--args", '{"regex_a":"a?","regex_b":"(|a)"}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["equivalent"] is True
    assert main(["--tool", "test_strings", "--args", "{bad"]) == 1
