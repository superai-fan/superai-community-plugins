"""Unit tests for superai-css-layout-lint."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_css_layout,
    audit_z_index_layers,
    compute_selector_specificity,
    extract_css_rules_summary,
    handle_tool_call,
)
from src.css_layout_lint import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-layout-lint"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_selector_specificity",
        "audit_z_index_layers",
        "audit_css_layout",
        "extract_css_rules_summary",
    ]


def test_compute_selector_specificity_ranking() -> None:
    res = compute_selector_specificity([
        "a:hover",
        "#app .nav > ul li.active::after",
        "div p span a b",
    ])
    assert res["highest"]["selector"] == "#app .nav > ul li.active::after"
    assert res["highest"]["specificity"] == [1, 2, 3]
    deep = [s for s in res["selectors"] if s["selector"] == "div p span a b"][0]
    assert deep["deep_chain"] is True


def test_audit_z_index_layers_and_scale() -> None:
    css = ".nav { z-index: 10; } .modal { z-index: 9999; } .back { z-index: -1; } .menu { z-index: 10; }"
    res = audit_z_index_layers(css, outlier_threshold=1000)
    assert res["total_z_index"] == 4
    assert len(res["outliers"]) == 1
    assert len(res["negatives"]) == 1
    assert "10" in res["duplicate_values"]
    assert "--z-base: 10;" in res["normalized_scale_css"]


def test_audit_css_layout_clean() -> None:
    css = ":root { --gap: 16px; } .card { display: flex; gap: var(--gap); max-width: 100%; }"
    res = audit_css_layout(css)
    assert res["healthy"] is True
    assert res["score"] == 100


def test_audit_css_layout_flags_issues() -> None:
    css = (
        ".hero { width: 100vw; color: red !important; }"
        ".hero { width: 1200px; background: blue !important; }"
        "#a #b .c { padding: 4px !important; z-index: 99999; }"
    )
    res = audit_css_layout(css, max_important=2)
    rules = {i["rule"] for i in res["issues"]}
    assert res["healthy"] is False
    assert {
        "duplicate-selector",
        "vw-overflow-risk",
        "fixed-wide-width",
        "high-id-specificity",
        "important-abuse",
        "z-index-outlier",
    } <= rules


def test_extract_css_rules_summary() -> None:
    css = "/* comment */ :root { --c: #fff; } @media (min-width: 768px) { .a, .b { color: var(--c); } }"
    res = extract_css_rules_summary(css)
    assert res["rule_count"] == 2
    assert res["selector_count"] == 3
    assert res["media_query_count"] == 1
    assert res["custom_properties"] == ["--c"]


def test_empty_selectors_error() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        compute_selector_specificity([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_css_rules_summary", {"css": ".x{color:red}"})
    assert res["rule_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
