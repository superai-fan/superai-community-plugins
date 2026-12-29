"""Unit tests for py_unused_deps."""

from __future__ import annotations

import json
import pytest

from src.py_unused_deps import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dependency_drift,
    extract_third_party_imports,
    handle_tool_call,
    main,
    parse_requirements_manifest,
    render_dep_audit_report,
)

MODULES = {
    "src/app.py": "import os\nimport json\nimport yaml\nfrom PIL import Image\nimport pydantic\n",
    "src/helper.py": "from .app import Image\n",
}

REQ_TXT = """# Core dependencies
pyyaml>=6.0
pillow>=10.0
click>=8.1
"""

PYPROJECT = """[project]
name = "demo"
dependencies = [
  "pyyaml>=6.0",
  "pillow>=10.0",
  "pydantic>=2.0",
]
"""


def test_extract_third_party_imports_aliases_and_stdlib() -> None:
    res = extract_third_party_imports(MODULES)
    assert res["packages"] == ["pillow", "pydantic", "pyyaml"]
    assert res["stdlib_count"] >= 2


def test_parse_requirements_and_pyproject() -> None:
    req = parse_requirements_manifest(REQ_TXT, "requirements")
    assert req["packages"] == ["click", "pillow", "pyyaml"]

    pyp = parse_requirements_manifest(PYPROJECT, "pyproject")
    assert pyp["packages"] == ["pillow", "pydantic", "pyyaml"]


def test_audit_dependency_drift_detects_missing_and_unused() -> None:
    res = audit_dependency_drift(MODULES, REQ_TXT, manifest_format="requirements")
    assert res["passed"] is False
    assert res["missing_from_manifest"] == ["pydantic"]
    assert res["unused_in_code"] == ["click"]


def test_audit_dependency_drift_passes_with_pyproject() -> None:
    res = audit_dependency_drift(MODULES, PYPROJECT, manifest_format="pyproject")
    assert res["passed"] is True
    assert res["missing_from_manifest"] == []
    assert res["unused_in_code"] == []


def test_audit_dependency_drift_ignore_unused() -> None:
    res = audit_dependency_drift(MODULES, REQ_TXT, ignore_unused=["click"])
    assert res["unused_in_code"] == []


def test_render_dep_audit_report_markdown() -> None:
    rep = render_dep_audit_report(MODULES, REQ_TXT)
    assert "DRIFT_FOUND" in rep["markdown"]
    assert "Missing From Manifest" in rep["markdown"]
    assert "Unused Declared Dependencies" in rep["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_third_party_imports({})
    with pytest.raises(ValueError, match="Syntax error"):
        extract_third_party_imports({"bad.py": "def f(:\n  pass"})
    with pytest.raises(ValueError):
        parse_requirements_manifest("", manifest_format="toml-unknown")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-py-unused-deps"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_dependency_drift", {"modules": MODULES, "requirements_text": PYPROJECT, "manifest_format": "pyproject"})
    assert out["passed"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
