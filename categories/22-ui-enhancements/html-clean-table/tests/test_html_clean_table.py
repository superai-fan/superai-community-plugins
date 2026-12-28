import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_table_markup,
    clean_and_fix_table,
    handle_tool_call,
    render_table_report,
    strip_table_legacy_attrs,
)
from src.html_clean_table import main

MESSY_TABLE = """
<table border="1" cellpadding="4" bgcolor="#ffffff">
  <tr><td align="left">Product</td><td width="100">Price</td></tr>
  <tr><td>Widget</td><td colspan="1">$10</td></tr>
</table>
"""


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-html-clean-table"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_table_markup",
        "clean_and_fix_table",
        "strip_table_legacy_attrs",
        "render_table_report",
    }


def test_audit_table_markup_flags_legacy_and_a11y():
    res = audit_table_markup(MESSY_TABLE)
    rules = {i["rule"] for i in res["issues"]}
    assert "table-legacy-attrs" in rules
    assert "table-missing-caption" in rules
    assert "table-missing-thead" in rules
    assert "table-missing-tbody" in rules
    assert "table-no-headers" in rules
    assert res["summary"]["passed"] is False


def test_clean_and_fix_table_produces_wcag_html():
    res = clean_and_fix_table(MESSY_TABLE, caption="Pricing", row_headers=True)
    out = res["html"]
    assert "<caption>Pricing</caption>" in out
    assert "<thead>" in out
    assert "<tbody>" in out
    assert 'scope="col"' in out
    assert 'scope="row"' in out
    assert "cellpadding" not in out
    assert "bgcolor" not in out
    assert 'role="region"' in out
    assert "overflow-x:auto" in out
    assert "https://" not in out


def test_strip_table_legacy_attrs_keeps_spans():
    raw = '<table border="1"><tr><th colspan="2" bgcolor="red">Title</th></tr></table>'
    res = strip_table_legacy_attrs(raw)
    assert res["removed_count"] == 2
    assert 'colspan="2"' in res["html"]
    assert "bgcolor" not in res["html"]
    assert "border" not in res["html"]


def test_render_table_report_improves_score():
    rep = render_table_report(MESSY_TABLE, caption="Summary", row_headers=True)
    assert rep["score_after"] > rep["score_before"]
    assert rep["passed_after"] is True
    assert rep["score_after"] >= 90.0


def test_clean_table_escapes_content():
    raw = "<table><tr><td><b>A</b></td></tr><tr><td>&lt;x&gt;</td></tr></table>"
    out = clean_and_fix_table(raw)["html"]
    assert "&lt;x&gt;" in out


def test_handle_tool_call_and_errors():
    out = handle_tool_call("strip_table_legacy_attrs", {"html": '<table border="1"><tr><td>1</td></tr></table>'})
    assert out["removed_count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="No <table>"):
        audit_table_markup("<p>no table</p>")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "render_table_report",
        "--args",
        json.dumps({"html": MESSY_TABLE, "caption": "Demo"}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed_after"] is True
