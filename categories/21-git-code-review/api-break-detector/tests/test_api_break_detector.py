"""Unit tests for api_break_detector."""

from __future__ import annotations

import json
import pytest

from src.api_break_detector import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_api_snapshots,
    extract_public_api,
    handle_tool_call,
    main,
    recommend_semver_bump,
    render_api_diff_report,
)

OLD_MOD = """
__all__ = ["compute", "Client", "VERSION"]

VERSION: str = "1.0"

def _helper():
    return 1

def compute(x: int, y: int = 2) -> int:
    return x + y

class Client:
    def fetch(self, key: str, timeout: int = 5) -> str:
        return key
"""


def test_extract_public_api_respects_dunder_all() -> None:
    api = extract_public_api(OLD_MOD, module_name="pkg.mod")
    assert api["has_dunder_all"] is True
    assert list(api["functions"].keys()) == ["compute"]
    assert list(api["classes"].keys()) == ["Client"]
    assert list(api["constants"].keys()) == ["VERSION"]
    assert "_helper" not in api["functions"]


def test_compare_detects_removed_symbol_and_param_changes() -> None:
    new_mod = """
__all__ = ["compute"]

def compute(y: int, x: str) -> float:
    return float(y)
"""
    diff = compare_api_snapshots(OLD_MOD, new_mod, module_name="pkg.mod")
    kinds = {c["kind"] for c in diff["changes"]}
    assert diff["has_breaking_changes"] is True
    assert "class_removed" in kinds
    assert "constant_removed" in kinds
    assert "parameter_reordered" in kinds
    assert "default_removed" in kinds
    assert "annotation_changed" in kinds
    assert "return_annotation_changed" in kinds


def test_compare_detects_added_required_and_optional_params() -> None:
    old = "def run(a: int) -> None:\n    pass\n"
    new_opt = "def run(a: int, verbose: bool = False) -> None:\n    pass\n"
    diff_opt = compare_api_snapshots(old, new_opt)
    assert diff_opt["has_breaking_changes"] is False
    assert diff_opt["minor_count"] == 1
    assert diff_opt["changes"][0]["kind"] == "optional_parameter_added"

    new_req = "def run(a: int, mode: str) -> None:\n    pass\n"
    diff_req = compare_api_snapshots(old, new_req)
    assert diff_req["has_breaking_changes"] is True
    assert diff_req["changes"][0]["kind"] == "required_parameter_added"


def test_compare_detects_async_and_method_removal() -> None:
    old = "class Svc:\n    def call(self) -> int:\n        return 1\n    def close(self) -> None:\n        pass\n"
    new = "class Svc:\n    async def call(self) -> int:\n        return 1\n"
    diff = compare_api_snapshots(old, new)
    kinds = {c["kind"] for c in diff["changes"]}
    assert "async_changed" in kinds
    assert "method_removed" in kinds


def test_recommend_semver_bump_levels() -> None:
    old = "def add(a: int, b: int) -> int:\n    return a + b\n"
    same_api = "def add(a: int, b: int) -> int:\n    return b + a\n"
    added_fn = old + "\ndef sub(a: int, b: int) -> int:\n    return a - b\n"
    removed_fn = "def mul(a: int, b: int) -> int:\n    return a * b\n"

    assert recommend_semver_bump(old, old)["recommended_bump"] == "none"
    assert recommend_semver_bump(old, same_api)["recommended_bump"] == "patch"
    assert recommend_semver_bump(old, added_fn)["recommended_bump"] == "minor"
    assert recommend_semver_bump(old, removed_fn)["recommended_bump"] == "major"


def test_render_api_diff_report_markdown() -> None:
    new = OLD_MOD.replace("def compute(x: int, y: int = 2) -> int:", "def compute(x: int, y: int = 2, z: int = 0) -> int:")
    res = render_api_diff_report(OLD_MOD, new, module_name="pkg.mod")
    md = res["markdown"]
    assert "## API Compatibility Report: `pkg.mod`" in md
    assert "### Backward-Compatible Changes" in md
    assert "`minor`" in md


def test_syntax_error_and_dispatch_errors() -> None:
    with pytest.raises(ValueError, match="Syntax error"):
        extract_public_api("def broken(:\n    pass")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-api-break-detector"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call(
        "recommend_semver_bump",
        {"old_source": "def f(): pass\n", "new_source": "def f(): pass\ndef g(): pass\n"},
    )
    assert out["recommended_bump"] == "minor"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
