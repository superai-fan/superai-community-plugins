"""Unit tests for py-class-mro-qa."""

from __future__ import annotations

import json
import pytest

from src.py_class_mro_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_inheritance,
    compute_module_mros,
    find_method_overrides,
    handle_tool_call,
    main,
    render_mro_report,
)


DIAMOND_SRC = '''
class Root:
    def __init__(self, val):
        self.val = val
    def run(self, item):
        return item

class Left(Root):
    def run(self, item):
        return super().run(item)

class Right(Root):
    def __init__(self, val):
        self.val = val

class Leaf(Left, Right):
    def run(self, item, extra):
        return item
'''

BROKEN_MRO_SRC = '''
class Alpha:
    pass
class Beta(Alpha):
    pass
class Gamma(Alpha, Beta):
    pass
'''


def test_compute_module_mros_resolves_diamond_c3():
    res = compute_module_mros(DIAMOND_SRC, filename="diamond.py")
    assert res["mro_error_count"] == 0
    leaf = next(c for c in res["classes"] if c["name"] == "Leaf")
    assert leaf["mro"] == ["Leaf", "Left", "Right", "Root", "object"]
    assert leaf["diamond_ancestors"] == ["Root"]


def test_compute_module_mros_catches_inconsistent_c3():
    res = compute_module_mros(BROKEN_MRO_SRC, filename="bad_mro.py")
    assert res["mro_error_count"] == 1
    gamma = next(c for c in res["classes"] if c["name"] == "Gamma")
    assert gamma["mro"] is None
    assert "Inconsistent C3" in gamma["error"]


def test_find_method_overrides_detects_missing_super_and_arity_drift():
    ovr = find_method_overrides(DIAMOND_SRC)
    assert ovr["missing_super_init_count"] == 1
    assert ovr["incompatible_count"] == 1
    leaf_run = next(o for o in ovr["overrides"] if o["class_name"] == "Leaf" and o["method"] == "run")
    assert leaf_run["incompatible_arity"] is True


def test_audit_inheritance_flags_mro_error_and_override_bugs():
    aud = audit_inheritance(DIAMOND_SRC)
    assert aud["passed"] is False
    rules = {f["rule"] for f in aud["findings"]}
    assert {"diamond_inheritance", "missing_super_init", "override_arity_drift"}.issubset(rules)


def test_clean_hierarchy_passes():
    src = """
class Base:
    def __init__(self):
        self.ready = True
class Child(Base):
    def __init__(self):
        super().__init__()
"""
    aud = audit_inheritance(src)
    assert aud["passed"] is True
    assert aud["finding_count"] == 0


def test_render_mro_report_markdown():
    rep = render_mro_report(DIAMOND_SRC, filename="diamond.py")
    md = rep["markdown"]
    assert "# Class MRO Audit Report: diamond.py" in md
    assert "C3 MRO Table" in md
    assert "override_arity_drift" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        compute_module_mros("class Bad(:\n    pass\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("compute_module_mros", {"source": DIAMOND_SRC})
    assert res["class_count"] == 4
    assert PLUGIN_ID == "superai-py-class-mro-qa"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "compute_module_mros",
        "audit_inheritance",
        "find_method_overrides",
        "render_mro_report",
    }
