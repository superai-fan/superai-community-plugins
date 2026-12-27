"""Unit tests for diff-api-surface."""

from __future__ import annotations

import json
import pytest

from src.diff_api_surface import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dunder_all,
    diff_api_surfaces,
    extract_api_surface,
    handle_tool_call,
    main,
    render_surface_report,
)


BASELINE_MOD = '''
__all__ = ["alpha", "beta", "Engine"]

def alpha(first, second):
    return first + second

def beta(value):
    return value

class Engine:
    pass
'''

DRIFTED_MOD = '''
__all__ = ["alpha", "alpha", "ghost", "_internal"]

def alpha(first, second, third=0):
    return first + second + third

def _internal():
    return 0

def unlisted_helper():
    return 1
'''


def test_extract_api_surface_reads_all_and_signatures():
    surf = extract_api_surface(BASELINE_MOD, filename="pkg.py")
    assert surf["has_dunder_all"] is True
    assert surf["effective_exports"] == ["Engine", "alpha", "beta"]
    assert surf["signatures"]["alpha"] == "def(first, second)"


def test_audit_dunder_all_passes_clean_module():
    res = audit_dunder_all(BASELINE_MOD, filename="pkg.py")
    assert res["passed"] is True
    assert res["finding_count"] == 0


def test_audit_dunder_all_catches_undefined_duplicate_private_and_unlisted():
    res = audit_dunder_all(DRIFTED_MOD, filename="drifted.py")
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert rules == {
        "duplicate_export",
        "undefined_export",
        "private_symbol_leaked",
        "unlisted_public_symbol",
    }


def test_audit_flags_missing_dunder_all_when_required():
    res = audit_dunder_all("def public_fn():\n    return 1\n", require_dunder_all=True)
    assert res["passed"] is False
    assert res["findings"][0]["rule"] == "missing_dunder_all"


def test_diff_api_surfaces_detects_added_removed_and_sig_change():
    diff = diff_api_surfaces(BASELINE_MOD, DRIFTED_MOD, filename="pkg.py")
    assert diff["is_breaking"] is True
    assert diff["breaking_risk"] == "high"
    assert diff["removed"] == ["Engine", "beta"]
    assert diff["added"] == ["_internal", "ghost"]
    assert diff["changed_signatures"][0]["symbol"] == "alpha"


def test_render_surface_report_markdown_with_diff():
    rep = render_surface_report(DRIFTED_MOD, baseline_source=BASELINE_MOD, filename="pkg.py")
    md = rep["markdown"]
    assert "# API Surface Audit: pkg.py" in md
    assert "Surface Diff" in md
    assert "Signature changed `alpha`" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        extract_api_surface("def broken(:\n    return 1\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("no_such_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("audit_dunder_all", {"source": BASELINE_MOD})
    assert res["passed"] is True
    assert PLUGIN_ID == "superai-diff-api-surface"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "extract_api_surface",
        "audit_dunder_all",
        "diff_api_surfaces",
        "render_surface_report",
    }
