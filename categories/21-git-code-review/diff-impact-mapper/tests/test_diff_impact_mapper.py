"""Unit tests for diff_impact_mapper."""

from __future__ import annotations

import json
import pytest

from src.diff_impact_mapper import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_import_graph,
    generate_impact_summary,
    handle_tool_call,
    main,
    map_diff_symbols,
    select_impacted_tests,
)

MODULES = {
    "src/core.py": "def normalize(val):\n    return val.strip()\n\nclass Engine:\n    def run(self, x):\n        return normalize(x)\n",
    "src/service.py": "from src.core import Engine\n\ndef execute(x):\n    return Engine().run(x)\n",
    "src/unrelated.py": "def ping():\n    return 'pong'\n",
    "tests/test_core.py": "from src.core import normalize\n\ndef test_norm():\n    assert normalize(' a ') == 'a'\n",
    "tests/test_service.py": "from src.service import execute\n\ndef test_exec():\n    assert execute(' hi ') == 'hi'\n",
    "tests/test_unrelated.py": "from src.unrelated import ping\n\ndef test_ping():\n    assert ping() == 'pong'\n",
}

DIFF_CORE = """diff --git a/src/core.py b/src/core.py
--- a/src/core.py
+++ b/src/core.py
@@ -1,2 +1,2 @@
 def normalize(val):
-    return val
+    return val.strip()
"""


def test_map_diff_symbols_hits_enclosing_function() -> None:
    res = map_diff_symbols(DIFF_CORE, MODULES)
    assert res["changed_files"] == ["src/core.py"]
    assert res["changed_symbols"] == ["src/core.py:normalize"]
    assert res["files"][0]["symbols"][0]["kind"] == "function"


def test_build_import_graph_forward_and_reverse() -> None:
    graph = build_import_graph(MODULES)
    assert graph["module_count"] == 6
    assert "src/core.py" in graph["forward"]["src/service.py"]
    assert "src/service.py" in graph["reverse"]["src/core.py"]
    assert "tests/test_core.py" in graph["reverse"]["src/core.py"]


def test_build_import_graph_relative_import() -> None:
    mods = {
        "pkg/util.py": "X = 1\n",
        "pkg/app.py": "from .util import X\n",
    }
    graph = build_import_graph(mods)
    assert graph["forward"]["pkg/app.py"] == ["pkg/util.py"]


def test_select_impacted_tests_transitive_and_prunes_unrelated() -> None:
    res = select_impacted_tests(DIFF_CORE, MODULES)
    assert res["impacted_tests"] == ["tests/test_core.py", "tests/test_service.py"]
    assert "tests/test_unrelated.py" not in res["impacted_tests"]
    assert res["direct_tests"] == ["tests/test_core.py"]
    assert res["test_reduction_pct"] > 30.0
    assert "pytest tests/test_core.py tests/test_service.py" == res["recommended_command"]


def test_select_impacted_tests_respects_max_depth() -> None:
    res = select_impacted_tests(DIFF_CORE, MODULES, max_depth=1)
    assert res["impacted_tests"] == ["tests/test_core.py"]


def test_generate_impact_summary_markdown() -> None:
    res = generate_impact_summary(DIFF_CORE, MODULES)
    md = res["markdown"]
    assert "## Diff Impact Summary" in md
    assert "src/core.py:normalize" in md
    assert "tests/test_service.py" in md


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        map_diff_symbols("   ", MODULES)
    with pytest.raises(ValueError):
        build_import_graph({})
    with pytest.raises(ValueError):
        select_impacted_tests(DIFF_CORE, MODULES, max_depth=-1)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-diff-impact-mapper"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("build_import_graph", {"modules": MODULES})
    assert out["edge_count"] >= 4

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
