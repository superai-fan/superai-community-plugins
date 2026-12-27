"""Tests for css-grid-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import css_grid_auditor as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-css-grid-auditor"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_grid_areas_valid_and_invalid() -> None:
    ok = mod.validate_grid_areas(rows=["head head", "nav main", "foot foot"])
    assert ok["valid"] is True
    assert ok["column_count"] == 2
    assert ok["areas"]["nav"]["rectangular"] is True

    bad = mod.validate_grid_areas(rows=["a a", "a b", "c"])
    codes = {e["code"] for e in bad["errors"]}
    assert {"uneven_row_columns", "non_rectangular_area"}.issubset(codes)


def test_parse_grid_tracks_flags_traps() -> None:
    bad = mod.parse_grid_tracks("repeat(auto-fit, 200px) minmax(500px, 1fr) minmax(300px, 100px)")
    codes = {i["code"] for i in bad["issues"]}
    assert {"auto_repeat_without_minmax", "wide_minmax_overflow", "inverted_minmax"}.issubset(codes)


def test_detect_grid_overlaps() -> None:
    res = mod.detect_grid_overlaps([
        {"name": "header", "col": "1 / 4", "row": "1 / 2"},
        {"name": "badge", "col": "3 / span 2", "row": "1 / 2"},
        {"name": "body", "col": "1 / 4", "row": "2 / 4"},
    ])
    assert res["has_overlaps"] is True
    assert res["overlap_count"] == 1
    assert res["overlaps"][0]["item_a"] == "header"
    assert res["overlaps"][0]["item_b"] == "badge"


def test_audit_grid_css_clean_and_flawed() -> None:
    gen = mod.generate_grid_scaffold(rows=["head head", "side main"])
    assert gen["audit"]["score"] == 100
    assert gen["audit"]["grade"] == "A"

    bad_css = """
    .bad {
      display: grid;
      grid-template-columns: minmax(400px, 200px);
      grid-template-areas: "a a" "a b";
    }
    """
    audit = mod.audit_grid_css(bad_css)
    assert audit["score"] < 60


def test_validate_grid_areas_from_css_string() -> None:
    res = mod.validate_grid_areas(areas_css='"one two" "one ."')
    assert res["valid"] is True


def test_no_overlaps_case() -> None:
    res = mod.detect_grid_overlaps([
        {"name": "left", "col": 1, "row": 1},
        {"name": "right", "col": 2, "row": 1},
    ])
    assert res["has_overlaps"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("validate_grid_areas", {})["ok"] is False
    assert mod.handle_tool("generate_grid_scaffold", {"rows": ["a a", "a b"]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"rows": ["h h", "s m"]})
    assert mod.main(["--tool", "validate_grid_areas", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["valid"] is True
