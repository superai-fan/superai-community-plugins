"""Unit tests for py-lint-cognitive."""

from __future__ import annotations

import json
import pytest

from src.py_lint_cognitive import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_class_cohesion,
    analyze_function_coupling,
    handle_tool_call,
    main,
    render_architecture_report,
    suggest_class_splits,
)


COHESIVE_SRC = '''
class CounterBox:
    def __init__(self):
        self.count = 0

    def inc(self):
        self.count += 1

    def get(self):
        return self.count
'''

SPLIT_SRC = '''
class MegaManager:
    def __init__(self):
        self.users = []
        self.invoices = []
        self.logs = []

    def add_user(self, name):
        self.users.append(name)

    def count_users(self):
        return len(self.users)

    def add_invoice(self, inv):
        self.invoices.append(inv)

    def count_invoices(self):
        return len(self.invoices)

    def write_log(self, msg):
        self.logs.append(msg)
'''

COUPLED_SRC = '''
def helper_a(val):
    return val + 1

def helper_b(val):
    return val * 2

def orchestrate(val):
    return helper_b(helper_a(val)) + len([val]) + str(val).__len__()
'''


def test_cohesive_class_has_lcom4_one():
    res = analyze_class_cohesion(COHESIVE_SRC, filename="box.py")
    assert res["class_count"] == 1
    cls = res["classes"][0]
    assert cls["lcom4"] == 1
    assert cls["cohesion"] == "high"
    assert cls["god_class_hint"] is False


def test_low_cohesion_class_triggers_lcom4_three_and_god_hint():
    res = analyze_class_cohesion(SPLIT_SRC, filename="mega.py")
    cls = res["classes"][0]
    assert cls["lcom4"] == 3
    assert cls["cohesion"] == "low"
    assert cls["god_class_hint"] is True


def test_suggest_class_splits_groups_connected_methods():
    spl = suggest_class_splits(SPLIT_SRC)
    assert spl["split_candidate_count"] == 1
    groups = spl["suggestions"][0]["suggested_groups"]
    assert len(groups) == 3
    method_sets = [set(g["methods"]) for g in groups]
    assert {"add_user", "count_users"} in method_sets
    assert {"add_invoice", "count_invoices"} in method_sets


def test_analyze_function_coupling_computes_fan_in_and_out():
    res = analyze_function_coupling(COUPLED_SRC)
    by_name = {f["name"]: f for f in res["functions"]}
    assert by_name["helper_a"]["fan_in"] == 1
    assert by_name["orchestrate"]["fan_out"] >= 2
    assert set(by_name["orchestrate"]["internal_calls"]) == {"helper_a", "helper_b"}


def test_render_architecture_report_markdown():
    rep = render_architecture_report(SPLIT_SRC, filename="mega.py")
    md = rep["markdown"]
    assert "# Cohesion & Coupling Report: mega.py" in md
    assert "Suggested Splits" in md
    assert "`MegaManager`" in md


def test_empty_module_returns_zero_counts():
    assert analyze_class_cohesion("VALUE = 1\n")["class_count"] == 0
    assert analyze_function_coupling("VALUE = 1\n")["function_count"] == 0


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        analyze_class_cohesion("class Broken(:\n    pass\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("suggest_class_splits", {"source": SPLIT_SRC})
    assert res["split_candidate_count"] == 1
    assert PLUGIN_ID == "superai-py-lint-cognitive"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "analyze_class_cohesion",
        "analyze_function_coupling",
        "suggest_class_splits",
        "render_architecture_report",
    }
