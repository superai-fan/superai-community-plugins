"""Unit tests for md-code-tabs-gen plugin."""

from __future__ import annotations

import json

import pytest

from src.md_code_tabs_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_code_tab_parity,
    convert_mkdocs_to_docusaurus,
    handle_tool_call,
    main,
    parse_mkdocs_tabs,
    render_code_tabs,
)

TABS = [
    {"label": "Python", "lang": "python", "code": "print('<hello>')"},
    {"label": "TypeScript", "lang": "ts", "code": "console.log('hi')"},
]

MKDOCS_DOC = """# SDK

=== "Python"

    ```python
    x = 1
    ```

=== "TypeScript"

    ```ts
    const x = 1;
    ```

Next section.

=== "Python"

    ```python
    y = 2
    ```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-code-tabs-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "render_code_tabs",
        "parse_mkdocs_tabs",
        "convert_mkdocs_to_docusaurus",
        "audit_code_tab_parity",
    }


def test_render_code_tabs_mkdocs_and_myst() -> None:
    mk = render_code_tabs(TABS, target="mkdocs")
    assert '=== "Python"' in mk["output"]
    myst = render_code_tabs(TABS, target="myst")
    assert "::::{tab-set}" in myst["output"]
    assert ":::{tab-item} TypeScript" in myst["output"]


def test_render_code_tabs_docusaurus() -> None:
    docu = render_code_tabs(TABS, target="docusaurus")
    assert "<Tabs>" in docu["output"]
    assert '<TabItem value="python" label="Python">' in docu["output"]


def test_render_code_tabs_zero_js_html_escaped() -> None:
    out = render_code_tabs(TABS, target="html", group_id="sdk demo")
    assert 'type="radio"' in out["output"]
    assert "&lt;hello&gt;" in out["output"]
    assert "<script" not in out["output"].lower()


def test_parse_mkdocs_tabs() -> None:
    parsed = parse_mkdocs_tabs(MKDOCS_DOC)
    assert parsed["group_count"] == 2
    assert parsed["groups"][0]["labels"] == ["Python", "TypeScript"]
    assert parsed["groups"][1]["labels"] == ["Python"]


def test_convert_mkdocs_to_docusaurus() -> None:
    res = convert_mkdocs_to_docusaurus(MKDOCS_DOC)
    assert res["converted_groups"] == 2
    assert "<Tabs>" in res["markdown"]
    assert "Next section." in res["markdown"]


def test_audit_code_tab_parity() -> None:
    res = audit_code_tab_parity(MKDOCS_DOC)
    assert res["consistent"] is False
    assert res["missing"][0]["missing_labels"] == ["TypeScript"]


def test_errors_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unsupported target"):
        render_code_tabs(TABS, target="rst")
    with pytest.raises(ValueError, match="non-empty list"):
        render_code_tabs([])
    assert handle_tool_call("parse_mkdocs_tabs", {"markdown": MKDOCS_DOC})["group_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
