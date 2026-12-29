"""Unit tests for superai-ui-empty-states."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    REQUIRED_VARIANTS,
    TOOL_SPEC,
    audit_empty_coverage,
    compile_empty_matrix,
    export_empty_matrix_md,
    handle_tool_call,
    render_empty_preview_html,
)
from src.ui_empty_states import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ui-empty-states"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_empty_coverage",
        "compile_empty_matrix",
        "export_empty_matrix_md",
        "render_empty_preview_html",
    ]


def test_compile_empty_matrix_bilingual() -> None:
    res = compile_empty_matrix([{"name": "Projects", "name_zh": "项目"}])
    assert res["total_states"] == len(REQUIRED_VARIANTS)
    st = res["screens"][0]["states"]
    assert "projects" in st["first_run"]["en"]["body"].lower()
    assert "项目" in st["filtered_empty"]["zh"]["title"]


def test_audit_empty_coverage_gaps() -> None:
    screens = [
        {"name": "Projects", "states": {"first_run": {"title": "None", "cta": ""}}},
    ]
    res = audit_empty_coverage(screens)
    assert res["complete"] is False
    assert res["coverage_pct"] == 25.0
    assert any(g["rule"] == "missing-cta" for g in res["gaps"])


def test_audit_empty_coverage_complete() -> None:
    full_states = {v: {"title": "T", "cta": "Act"} for v in REQUIRED_VARIANTS}
    res = audit_empty_coverage([{"name": "Tasks", "states": full_states}])
    assert res["complete"] is True
    assert res["coverage_pct"] == 100.0


def test_export_empty_matrix_md() -> None:
    res = export_empty_matrix_md([{"name": "Docs", "name_zh": "文档"}], title="Matrix")
    assert "# Matrix" in res["markdown"]
    assert "`filtered_empty`" in res["markdown"]


def test_render_empty_preview_html_zero_cdn_and_escaped() -> None:
    res = render_empty_preview_html([{"name": "<Docs>", "name_zh": "文档"}], title="Preview <1>")
    markup = res["html"]
    assert res["card_count"] == 4
    assert "&lt;Docs&gt;" in markup
    assert "Preview &lt;1&gt;" in markup
    assert "<svg " in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_validation_error() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        compile_empty_matrix([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compile_empty_matrix", {"screens": [{"name": "Notes"}]})
    assert res["total_states"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
