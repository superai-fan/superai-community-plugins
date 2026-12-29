"""Unit tests for py-dataclass-lint."""

from __future__ import annotations

import json
import pytest

from src.py_dataclass_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dataclass_issues,
    handle_tool_call,
    inspect_dataclasses,
    main,
    render_dataclass_report,
    suggest_dataclass_fixes,
)


CLEAN_SRC = '''
from dataclasses import dataclass, field

@dataclass(frozen=True, slots=True)
class Point:
    coord_x: float
    coord_y: float
    tags: tuple[str, ...] = field(default_factory=tuple)
'''

BUGGY_SRC = '''
from dataclasses import dataclass

@dataclass(frozen=True, unsafe_hash=True)
class Config:
    name: str = "default"
    required_id: int
    items: list[str] = []

    def __post_init__(self):
        self.name = self.name.strip()

@dataclass(order=True, eq=False)
class BrokenOrder:
    rank: int
'''


def test_clean_dataclass_passes_all_checks():
    res = audit_dataclass_issues(CLEAN_SRC, filename="geom.py")
    assert res["passed"] is True
    assert res["finding_count"] == 0


def test_inspect_dataclasses_extracts_flags_and_fields():
    info = inspect_dataclasses(CLEAN_SRC, filename="geom.py")
    assert info["dataclass_count"] == 1
    dc = info["dataclasses"][0]
    assert dc["name"] == "Point"
    assert dc["flags"]["frozen"] is True
    assert dc["flags"]["slots"] is True
    assert dc["field_count"] == 3


def test_audit_catches_mutable_default_frozen_assign_and_order_bug():
    res = audit_dataclass_issues(BUGGY_SRC, filename="cfg.py")
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert {
        "mutable_default",
        "mutable_field_in_frozen",
        "frozen_post_init_assign",
        "unsafe_hash_enabled",
        "default_before_required",
        "order_without_eq",
        "missing_slots",
    }.issubset(rules)


def test_require_slots_false_suppresses_slots_warning():
    src = """
from dataclasses import dataclass
@dataclass
class Simple:
    val: int
"""
    assert audit_dataclass_issues(src, require_slots=False)["finding_count"] == 0
    assert audit_dataclass_issues(src, require_slots=True)["finding_count"] == 1


def test_suggest_dataclass_fixes_maps_rules():
    fixes = suggest_dataclass_fixes(BUGGY_SRC)
    assert fixes["suggestion_count"] >= 6
    assert any("default_factory" in s["fix"] for s in fixes["suggestions"])


def test_render_dataclass_report_markdown():
    rep = render_dataclass_report(BUGGY_SRC, filename="cfg.py")
    md = rep["markdown"]
    assert "# Dataclass Audit Report: cfg.py" in md
    assert "FAIL" in md
    assert "mutable_default" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        inspect_dataclasses("@dataclass\nclass Bad(:\n    pass\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("audit_dataclass_issues", {"source": CLEAN_SRC})
    assert res["passed"] is True
    assert PLUGIN_ID == "superai-py-dataclass-lint"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "inspect_dataclasses",
        "audit_dataclass_issues",
        "suggest_dataclass_fixes",
        "render_dataclass_report",
    }
