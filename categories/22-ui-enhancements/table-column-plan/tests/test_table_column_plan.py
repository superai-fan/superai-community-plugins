"""Unit tests for superai-table-column-plan."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_breakpoint_visibility,
    compute_sticky_offsets,
    handle_tool_call,
    plan_column_widths,
    render_table_html,
)
from src.table_column_plan import main


def _sample_cols() -> list[dict]:
    return [
        {"key": "select", "label": "Sel", "width_px": 48, "pin": "left", "priority": 1},
        {"key": "id", "label": "Order ID", "pin": "left", "priority": 1},
        {"key": "customer", "label": "Customer Name", "priority": 1},
        {"key": "total", "label": "Total", "type": "number", "priority": 2},
        {"key": "notes", "label": "Notes", "priority": 4},
        {"key": "actions", "label": "Actions", "width_px": 96, "pin": "right", "priority": 1},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-table-column-plan"
    assert [t["name"] for t in TOOL_SPEC] == [
        "plan_column_widths",
        "compute_breakpoint_visibility",
        "compute_sticky_offsets",
        "render_table_html",
    ]


def test_plan_column_widths_alignment_and_truncation() -> None:
    rows = [
        {"id": "ORD-001", "customer": "Ada Lovelace", "total": 120.5, "notes": "A very long note " * 6},
    ]
    res = plan_column_widths(_sample_cols(), rows=rows, container_width=700)
    by_key = {c["key"]: c for c in res["columns"]}
    assert by_key["total"]["align"] == "right"
    assert by_key["total"]["tabular_nums"] is True
    assert by_key["notes"]["truncate"] is True
    assert round(sum(c["width_pct"] for c in res["columns"]), 0) == 100.0


def test_plan_column_widths_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        plan_column_widths([])
    with pytest.raises(ValueError, match="container_width"):
        plan_column_widths(_sample_cols(), container_width=100)


def test_compute_breakpoint_visibility() -> None:
    vis = compute_breakpoint_visibility(_sample_cols())
    xs = vis["breakpoints"]["xs"]
    xl = vis["breakpoints"]["xl"]
    assert "select" in xs["visible_columns"]
    assert "notes" in xs["folded_columns"]
    assert "notes" in xl["visible_columns"]


def test_compute_sticky_offsets_and_warning() -> None:
    res = compute_sticky_offsets(_sample_cols(), container_width=800)
    by_key = {c["key"]: c for c in res["columns"]}
    assert by_key["select"]["left_px"] == 0.0
    assert by_key["id"]["left_px"] == 48.0
    assert by_key["actions"]["right_px"] == 0.0

    crowded = compute_sticky_offsets(
        [
            {"key": "a", "width_px": 250, "pin": "left"},
            {"key": "b", "width_px": 250, "pin": "right"},
            {"key": "c", "width_px": 120},
        ],
        container_width=600,
    )
    assert crowded["warnings"]


def test_render_table_html_zero_cdn_and_escaped() -> None:
    rows = [{"select": "x", "id": "<b>1</b>", "customer": "Grace", "total": 99.0, "notes": "ok", "actions": "..."}]
    res = render_table_html(_sample_cols(), rows=rows, caption="Orders <v1>")
    markup = res["html"]
    assert "<caption>Orders &lt;v1&gt;</caption>" in markup
    assert 'scope="col"' in markup
    assert 'aria-sort="none"' in markup
    assert "&lt;b&gt;1&lt;/b&gt;" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("plan_column_widths", {"columns": _sample_cols()})
    assert res["column_count"] == 6
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID


def test_cjk_header_width_estimation() -> None:
    res = plan_column_widths(
        [{"key": "a", "label": "订单编号"}, {"key": "b", "label": "ID"}],
        container_width=600,
    )
    by_key = {c["key"]: c for c in res["columns"]}
    assert by_key["a"]["min_width_px"] > by_key["b"]["min_width_px"]
