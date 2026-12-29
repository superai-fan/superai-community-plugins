"""Unit tests for py_import_sorter."""

from __future__ import annotations

import json
import pytest

from src.py_import_sorter import (
    PLUGIN_ID,
    TOOL_SPEC,
    classify_imports,
    format_sorted_imports,
    handle_tool_call,
    main,
    render_import_audit_report,
    validate_import_order,
)

MESSY_IMPORTS = """import pydantic
import os
import json
import os
from __future__ import annotations
from .helpers import util
import mypkg.core
"""

CLEAN_IMPORTS = """from __future__ import annotations

import json
import os

import pydantic

import mypkg.core
from .helpers import util
"""


def test_classify_imports_four_groups() -> None:
    res = classify_imports(MESSY_IMPORTS, local_packages=["mypkg"])
    assert res["groups"]["future"] == ["from __future__ import annotations"]
    assert "import os" in res["groups"]["stdlib"]
    assert res["groups"]["third_party"] == ["import pydantic"]
    assert len(res["groups"]["local"]) == 2


def test_validate_import_order_detects_all_issues() -> None:
    res = validate_import_order(MESSY_IMPORTS, local_packages=["mypkg"])
    assert res["valid"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert "wrong_group_order" in rules
    assert "unsorted_within_group" in rules
    assert "duplicate_import" in rules


def test_validate_import_order_passes_clean() -> None:
    res = validate_import_order(CLEAN_IMPORTS, local_packages=["mypkg"])
    assert res["valid"] is True
    assert res["findings"] == []


def test_format_sorted_imports_dedups_and_orders() -> None:
    res = format_sorted_imports(MESSY_IMPORTS, local_packages=["mypkg"])
    assert res["group_count"] == 4
    text = res["formatted_imports"]
    assert text.index("__future__") < text.index("import json") < text.index("import pydantic") < text.index("mypkg")
    assert text.count("import os") == 1


def test_render_import_audit_report() -> None:
    rep = render_import_audit_report(MESSY_IMPORTS, local_packages=["mypkg"], filename="app.py")
    assert "NEEDS_SORTING" in rep["markdown"]
    assert "Canonical Import Block" in rep["markdown"]


def test_empty_source_valid() -> None:
    res = validate_import_order("x = 1\n")
    assert res["valid"] is True
    assert res["import_count"] == 0


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError, match="Syntax error"):
        validate_import_order("import (")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-py-import-sorter"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("validate_import_order", {"source": CLEAN_IMPORTS, "local_packages": ["mypkg"]})
    assert out["valid"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
