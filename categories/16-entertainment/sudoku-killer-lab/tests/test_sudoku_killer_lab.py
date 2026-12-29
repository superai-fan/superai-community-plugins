"""Unit tests for sudoku-killer-lab."""

import pytest

from src.sudoku_killer_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    list_cage_combinations,
    render_killer_svg,
    solve_killer,
    validate_cages,
)


def _sample_4x4_cages() -> list[dict]:
    return [
        {"sum": 3, "cells": [[0, 0], [0, 1]]},
        {"sum": 7, "cells": [[0, 2], [0, 3]]},
        {"sum": 7, "cells": [[1, 0], [1, 1]]},
        {"sum": 3, "cells": [[1, 2], [1, 3]]},
        {"sum": 6, "cells": [[2, 0], [2, 1]]},
        {"sum": 4, "cells": [[2, 2], [2, 3]]},
        {"sum": 4, "cells": [[3, 0], [3, 1]]},
        {"sum": 6, "cells": [[3, 2], [3, 3]]},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-sudoku-killer-lab"
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_cage_combinations",
        "validate_cages",
        "solve_killer",
        "render_killer_svg",
    }


def test_list_cage_combinations_unique_and_filtered() -> None:
    c17 = list_cage_combinations(17, 2)
    assert c17["combinations"] == [[8, 9]]
    assert c17["unique_solution"] is True

    c10 = list_cage_combinations(10, 3, include=[1], exclude=[9])
    assert all(1 in combo and 9 not in combo and sum(combo) == 10 for combo in c10["combinations"])


def test_list_cage_combinations_impossible() -> None:
    res = list_cage_combinations(20, 2, max_digit=9)
    assert res["combination_count"] == 0
    assert "outside" in res["impossible_reason"]


def test_validate_cages_valid_and_invalid() -> None:
    ok = validate_cages(4, _sample_4x4_cages())
    assert ok["valid"] is True
    assert ok["expected_house_sum"] == 10

    bad = _sample_4x4_cages()[:-1]
    res = validate_cages(4, bad)
    assert res["valid"] is False
    assert any("cover" in msg for msg in res["issues"])


def test_solve_killer_4x4() -> None:
    sol = solve_killer(4, _sample_4x4_cages())
    assert sol["solved"] is True
    assert sol["valid_solution"] is True
    assert sol["solution"] is not None


def test_validate_cages_checks_partial_grid() -> None:
    sol = solve_killer(4, _sample_4x4_cages())["solution"]
    assert validate_cages(4, _sample_4x4_cages(), grid=sol)["valid"] is True
    broken = [r[:] for r in sol]
    broken[0][0] = broken[0][1]
    assert validate_cages(4, _sample_4x4_cages(), grid=broken)["valid"] is False


def test_render_killer_svg_zero_cdn() -> None:
    sol = solve_killer(4, _sample_4x4_cages())["solution"]
    out = render_killer_svg(4, _sample_4x4_cages(), grid=sol, title="Demo 4x4")
    svg = out["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("list_cage_combinations", {"target": 3, "count": 2})
    assert out["combinations"] == [[1, 2]]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="size"):
        validate_cages(5, [])
