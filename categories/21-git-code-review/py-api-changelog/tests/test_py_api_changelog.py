"""Unit tests for py_api_changelog."""

from __future__ import annotations

import json
import pytest

from src.py_api_changelog import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_package_apis,
    extract_package_surface,
    generate_api_release_notes,
    handle_tool_call,
    main,
    summarize_migration_risk,
)

OLD_PKG = {
    "pkg/core.py": (
        "def run(x: int) -> int:\n"
        "    return x\n\n"
        "def legacy():\n"
        "    return 0\n\n"
        "def old_removed():\n"
        "    return -1\n"
    )
}

NEW_PKG = {
    "pkg/core.py": (
        "def run(x: int, strict: bool = False) -> int:\n"
        "    return x\n\n"
        "def legacy():\n"
        '    """Deprecated: use run() instead."""\n'
        "    return 0\n\n"
        "def helper(name: str) -> str:\n"
        "    return name\n"
    )
}


def test_extract_package_surface() -> None:
    res = extract_package_surface(OLD_PKG)
    assert res["symbol_count"] == 3


def test_diff_package_apis_all_four_buckets() -> None:
    diff = diff_package_apis(OLD_PKG, NEW_PKG)
    assert diff["recommended_bump"] == "major"
    assert diff["counts"] == {"added": 1, "changed": 1, "deprecated": 1, "removed": 1}


def test_generate_api_release_notes_markdown() -> None:
    rep = generate_api_release_notes(OLD_PKG, NEW_PKG, version="2.0.0")
    md = rep["markdown"]
    assert "## [2.0.0] API Changes" in md
    assert "### Added" in md
    assert "### Changed" in md
    assert "### Deprecated" in md
    assert "### Removed" in md


def test_generate_api_release_notes_no_changes() -> None:
    rep = generate_api_release_notes(OLD_PKG, OLD_PKG, version="1.0.1")
    assert rep["diff"]["recommended_bump"] == "patch"
    assert "No public API surface changes" in rep["markdown"]


def test_summarize_migration_risk() -> None:
    res = summarize_migration_risk(OLD_PKG, NEW_PKG)
    assert res["risk_level"] == "medium"
    assert res["breaking_count"] == 2
    assert len(res["migration_checklist"]) == 3


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_package_surface({})
    with pytest.raises(ValueError, match="Syntax error"):
        extract_package_surface({"bad.py": "def f(:\n  pass"})
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_class_and_method_diff() -> None:
    old = {"m.py": "class Svc:\n    def get(self): pass\n"}
    new = {"m.py": "class Svc:\n    def get(self): pass\n    def put(self): pass\n"}
    diff = diff_package_apis(old, new)
    assert diff["recommended_bump"] == "minor"
    assert diff["added"][0]["symbol"] == "Svc.put"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-py-api-changelog"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("diff_package_apis", {"old_modules": OLD_PKG, "new_modules": NEW_PKG})
    assert out["counts"]["removed"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
