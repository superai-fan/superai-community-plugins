"""Tests for plugin-sat-solver."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_PLUGINS = [
    {"id": "app-core", "requires": [["auth-oauth", "auth-token"]], "platforms": ["linux", "windows"]},
    {"id": "auth-oauth", "conflicts": ["auth-token"], "platforms": ["linux", "windows"]},
    {"id": "auth-token", "platforms": ["linux"]},
    {"id": "win-bridge", "platforms": ["windows"], "requires": ["auth-oauth"]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-sat-solver"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_solve_install_constraints_sat() -> None:
    res = handle_tool(
        "solve_install_constraints",
        {"plugins": SAMPLE_PLUGINS, "required": ["app-core"], "platform": "windows"},
    )
    assert res["ok"] is True
    assert res["result"]["satisfiable"] is True
    assert "app-core" in res["result"]["selected"]
    assert "auth-oauth" in res["result"]["selected"]
    assert "auth-token" not in res["result"]["selected"]


def test_explain_unsat_conflicts_core() -> None:
    res = handle_tool(
        "explain_unsat_conflicts",
        {"plugins": SAMPLE_PLUGINS, "required": ["auth-oauth", "auth-token"]},
    )
    assert res["ok"] is True
    assert res["result"]["satisfiable"] is False
    core = set(res["result"]["minimal_unsat_core"])
    assert "required:auth-oauth" in core
    assert "required:auth-token" in core
    assert any(label.startswith("conflict:") for label in core)


def test_compute_minimal_changes() -> None:
    res = handle_tool(
        "compute_minimal_changes",
        {
            "plugins": SAMPLE_PLUGINS,
            "current_installed": ["app-core", "auth-token"],
            "required": ["app-core", "win-bridge"],
            "platform": "windows",
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["satisfiable"] is True
    assert "auth-oauth" in data["to_install"]
    assert "win-bridge" in data["to_install"]
    assert "auth-token" in data["to_remove"]


def test_check_platform_matrix() -> None:
    res = handle_tool(
        "check_platform_matrix",
        {
            "plugins": SAMPLE_PLUGINS,
            "required": ["app-core", "auth-token"],
            "platforms": ["linux", "windows"],
        },
    )
    assert res["ok"] is True
    assert res["result"]["platforms"]["linux"]["satisfiable"] is True
    assert res["result"]["platforms"]["windows"]["satisfiable"] is False
    assert res["result"]["summary"]["unsatisfiable_platforms"] == 1


def test_extra_clauses_support() -> None:
    res = handle_tool(
        "solve_install_constraints",
        {"plugins": [{"id": "x"}, {"id": "y"}], "extra_clauses": [["x", "y"], ["!x"]]},
    )
    assert res["ok"] is True
    assert res["result"]["selected"] == ["y"]


def test_render_resolution_report_sat_and_unsat() -> None:
    sat = handle_tool("render_resolution_report", {"plugins": SAMPLE_PLUGINS, "required": ["app-core"]})
    assert sat["ok"] is True and sat["result"]["satisfiable"] is True
    assert "SATISFIABLE" in sat["result"]["markdown"]
    unsat = handle_tool("render_resolution_report", {"plugins": SAMPLE_PLUGINS, "required": ["auth-oauth", "auth-token"]})
    assert unsat["ok"] is True and unsat["result"]["satisfiable"] is False
    assert "Minimal Conflict Core" in unsat["result"]["markdown"]


def test_errors_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("solve_install_constraints", {"plugins": "bad"})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "solve_install_constraints", "--args", "{broken"]) == 2
    payload = json.dumps({"plugins": SAMPLE_PLUGINS, "required": ["app-core"]})
    assert main(["--tool", "solve_install_constraints", "--args", payload]) == 0
