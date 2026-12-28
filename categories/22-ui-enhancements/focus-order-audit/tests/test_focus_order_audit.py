"""Unit tests for superai-focus-order-audit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_focus_traps,
    audit_skip_and_landmarks,
    extract_tab_sequence,
    handle_tool_call,
    render_focus_map_svg,
)
from src.focus_order_audit import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-focus-order-audit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "extract_tab_sequence",
        "audit_focus_traps",
        "audit_skip_and_landmarks",
        "render_focus_map_svg",
    ]


def test_extract_tab_sequence_order() -> None:
    markup = (
        '<button id="nat1">Natural</button>'
        '<button id="pos2" tabindex="2">Second</button>'
        '<button id="pos1" tabindex="1">First</button>'
        '<button id="prog" tabindex="-1">Hidden</button>'
        '<button id="dis" disabled>Disabled</button>'
    )
    res = extract_tab_sequence(markup)
    assert [i["id"] for i in res["sequence"]] == ["pos1", "pos2", "nat1"]
    assert res["positive_tabindex_count"] == 2
    assert res["programmatic_only_count"] == 1


def test_audit_focus_traps_clean() -> None:
    markup = (
        '<a href="#main">Skip to main</a>'
        '<main id="main"><button>Save</button><input type="text"></main>'
    )
    res = audit_focus_traps(markup)
    assert res["passed"] is True
    assert res["score"] == 100


def test_audit_focus_traps_flags_all_antipatterns() -> None:
    markup = (
        '<div onclick="go()">Fake btn</div>'
        '<button tabindex="3" autofocus style="outline: none">Jump</button>'
        '<input autofocus>'
        '<div aria-hidden="true"><button>Trap</button></div>'
    )
    res = audit_focus_traps(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert res["passed"] is False
    assert {
        "clickable-non-button",
        "positive-tabindex",
        "outline-suppressed",
        "multiple-autofocus",
        "focusable-in-aria-hidden",
        "missing-main-landmark",
        "missing-skip-link",
    } <= rules


def test_audit_skip_and_landmarks() -> None:
    good = '<a href="#main">Skip to main</a><nav></nav><main id="main"></main>'
    res = audit_skip_and_landmarks(good)
    assert res["has_main"] is True
    assert res["has_valid_skip_link"] is True

    bad = '<a href="#missing">Skip</a><div>Content</div>'
    res_bad = audit_skip_and_landmarks(bad)
    rules = {i["rule"] for i in res_bad["issues"]}
    assert {"missing-main-landmark", "broken-skip-link"} <= rules


def test_render_focus_map_svg_zero_cdn() -> None:
    res = render_focus_map_svg('<button id="<a1>" tabindex="2">A</button><input id="b2">')
    assert res["total_tabbable"] == 2
    assert "<svg " in res["svg"]
    assert "&lt;a1&gt;" in res["svg"]
    assert "https://" not in res["svg"]
    assert "http://" not in res["svg"]


def test_empty_html_error() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        extract_tab_sequence("   ")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_tab_sequence", {"html": "<button>Go</button>"})
    assert res["total_tabbable"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
