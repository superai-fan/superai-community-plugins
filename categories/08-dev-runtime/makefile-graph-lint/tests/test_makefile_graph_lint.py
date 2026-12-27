"""Tests for makefile-graph-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import makefile_graph_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-makefile-graph-lint"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_makefile_targets_vars_and_phony() -> None:
    mk = (
        "PY := python\n"
        ".PHONY: all test\n"
        "all: build test\n"
        "build: src/app.py\n"
        "\t$(PY) -m build\n"
        "test:\n"
        "\t$(PY) -m pytest -q\n"
    )
    out = mod.handle_tool("parse_makefile", {"content": mk})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    res = out["result"]
    assert res["target_count"] == 3
    assert res["default_target"] == "all"
    assert "PY" in res["variables"]
    assert "test" in res["phony"]


def test_lint_makefile_detects_all_rules() -> None:
    mk = (
        "UNUSED_VAR := 1\n"
        "build: test\n"
        "    echo bad indent\n"
        "test: build\n"
        "\t$(MISSING_VAR) -q\n"
        "test:\n"
        "\ttrue\n"
    )
    out = mod.handle_tool("lint_makefile", {"content": mk})
    assert out["ok"] is True
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"MK001", "MK002", "MK003", "MK004", "MK005", "MK006"}.issubset(codes)


def test_plan_execution_order_and_external_prereqs() -> None:
    mk = (
        ".PHONY: all test lint build\n"
        "all: lint build test\n"
        "lint:\n\ttrue\n"
        "build: src/main.py\n\ttrue\n"
        "test: build\n\ttrue\n"
    )
    out = mod.handle_tool("plan_execution", {"content": mk, "target": "all"})
    assert out["ok"] is True
    order = out["result"]["execution_order"]
    assert order.index("build") < order.index("test")
    assert order[-1] == "all"
    assert out["result"]["external_prerequisites"] == ["src/main.py"]


def test_find_cycles_detects_circular_targets() -> None:
    mk = "a: b\nb: c\nc: a\n"
    out = mod.handle_tool("find_cycles", {"content": mk})
    assert out["ok"] is True
    assert out["result"]["has_cycles"] is True
    assert out["result"]["cycle_count"] == 1


def test_export_mermaid_diagram() -> None:
    mk = "all: build test\nbuild:\n\ttrue\ntest: build\n\ttrue\n"
    out = mod.handle_tool("export_mermaid", {"content": mk})
    assert out["ok"] is True
    assert "flowchart LR" in out["result"]["mermaid"]
    assert out["result"]["edge_count"] == 3


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("plan_execution", {"content": "# empty"})["ok"] is False
    assert mod.handle_tool("plan_execution", {"content": "a: b\nb: a\n"})["ok"] is False
    assert mod.handle_tool("plan_execution", {"content": "a:\n\ttrue\n", "target": "missing"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    mk = ".PHONY: test\ntest:\n\tpytest -q\n"
    assert mod.main(["--tool", "lint_makefile", "--args", json.dumps({"content": mk})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"
