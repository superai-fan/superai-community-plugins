"""Unit tests for import_layer_guard."""

from __future__ import annotations

import json
import pytest

from src.import_layer_guard import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_layer_matrix,
    check_layer_boundaries,
    handle_tool_call,
    main,
    render_layer_mermaid,
    suggest_layer_mapping,
)

CLEAN_MODS = {
    "shared/types.py": "ID = str\n",
    "domain/order.py": "from shared.types import ID\n",
    "application/checkout.py": "from domain.order import ID\n",
    "api/routes.py": "from application.checkout import ID\n",
}

LEAKY_MODS = {
    **CLEAN_MODS,
    "infra/db.py": "X = 1\n",
    "domain/order.py": "from shared.types import ID\nfrom infra.db import X\n",
}


def test_check_layer_boundaries_passes_clean_arch() -> None:
    res = check_layer_boundaries(CLEAN_MODS)
    assert res["passed"] is True
    assert res["violation_count"] == 0


def test_check_layer_boundaries_catches_domain_to_infra() -> None:
    res = check_layer_boundaries(LEAKY_MODS)
    assert res["passed"] is False
    assert res["violation_count"] == 1
    assert res["violations"][0]["from_layer"] == "domain"
    assert res["violations"][0]["to_layer"] == "infra"


def test_check_layer_boundaries_custom_rules_and_layer_map() -> None:
    mods = {"a.py": "import b\n", "b.py": "X = 1\n"}
    res = check_layer_boundaries(
        mods,
        allowed_rules={"core": ["core"], "io": ["core"]},
        layer_map={"a.py": "core", "b.py": "io"},
    )
    assert res["passed"] is False
    assert res["violation_count"] == 1


def test_build_layer_matrix() -> None:
    mat = build_layer_matrix(CLEAN_MODS)
    assert mat["matrix"]["domain"]["shared"] >= 1
    assert mat["matrix"]["api"]["application"] >= 1


def test_suggest_layer_mapping() -> None:
    res = suggest_layer_mapping(["src/domain/user.py", "src/infra/cache.py", "misc.py"])
    assert res["mapping"]["src/domain/user.py"] == "domain"
    assert res["mapping"]["src/infra/cache.py"] == "infra"
    assert res["unassigned"] == ["misc.py"]


def test_render_layer_mermaid_marks_violation() -> None:
    res = render_layer_mermaid(LEAKY_MODS)
    assert res["passed"] is False
    assert "flowchart LR" in res["mermaid"]
    assert "VIOLATION" in res["mermaid"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        check_layer_boundaries({})
    with pytest.raises(ValueError, match="Syntax error"):
        check_layer_boundaries({"domain/bad.py": "def x(:\n  pass"})
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-import-layer-guard"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("check_layer_boundaries", {"modules": CLEAN_MODS})
    assert out["passed"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
