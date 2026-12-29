"""Tests for superai-sat-cdcl-lite."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-sat-cdcl-lite"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/sat-cdcl-lite")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_solve_2sat_sat_and_unsat() -> None:
    sat = handle_tool("solve_2sat", {"clauses": [[1, 2], [-1, 2], [-2, 1]]})
    assert sat["ok"] is True
    assert sat["result"]["satisfiable"] is True
    assert sat["result"]["verified"] is True
    assert sat["result"]["assignment"] == {"1": True, "2": True}

    unsat = handle_tool("solve_2sat", {"clauses": [[1, 2], [1, -2], [-1, 2], [-1, -2]]})
    assert unsat["ok"] is True
    assert unsat["result"]["satisfiable"] is False


def test_solve_horn_sat_implication_chain() -> None:
    # (x1) & (x1 -> x2) & (x2 & x1 -> x3)
    res = handle_tool("solve_horn_sat", {"clauses": [[1], [-1, 2], [-1, -2, 3]]})
    assert res["ok"] is True
    assert res["result"]["satisfiable"] is True
    assert res["result"]["verified"] is True
    assert res["result"]["assignment"] == {"1": True, "2": True, "3": True}

    unsat = handle_tool("solve_horn_sat", {"clauses": [[1], [-1, 2], [-2]]})
    assert unsat["result"]["satisfiable"] is False


def test_solve_cnf_dimacs_sat() -> None:
    dimacs = "c sample 3-SAT\np cnf 3 3\n1 2 0\n-1 3 0\n-2 -3 0\n"
    res = handle_tool("solve_cnf", {"dimacs": dimacs})
    assert res["ok"] is True
    assert res["result"]["satisfiable"] is True
    assert res["result"]["verified"] is True


def test_solve_cnf_unsat_pigeonhole_2_in_1() -> None:
    res = handle_tool("solve_cnf", {"clauses": [[1, 2], [-1], [-2]]})
    assert res["ok"] is True
    assert res["result"]["satisfiable"] is False
    assert res["result"]["conflicts"] >= 1


def test_maxsat_greedy_unsat_formula() -> None:
    clauses = [[1], [-1], [1, 2], [-2, 3], [3]]
    res = handle_tool("maxsat_greedy", {"clauses": clauses, "weights": [1, 5, 2, 2, 3]})
    assert res["ok"] is True
    data = res["result"]
    assert data["satisfied_clauses"] == 4
    assert data["satisfied_weight"] == pytest.approx(12.0)


def test_solve_2sat_dimacs() -> None:
    dimacs = "p cnf 2 2\n1 2 0\n-1 -2 0\n"
    res = handle_tool("solve_2sat", {"dimacs": dimacs})
    assert res["ok"] is True
    assert res["result"]["satisfiable"] is True
    assert res["result"]["verified"] is True


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("solve_2sat", {"clauses": [[1, 2, 3]]})["ok"] is False
    assert handle_tool("solve_horn_sat", {"clauses": [[1, 2]]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "solve_2sat", "--args", '{"clauses":[[1,2],[-1,2]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verified"] is True
    assert main(["--tool", "solve_cnf", "--args", "{bad"]) == 1
