import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_heading_hierarchy,
    extract_heading_outline,
    generate_toc_nav_html,
    handle_tool_call,
    inject_skip_link,
)
from src.html_outline_toc import main

SAMPLE_HTML = """
<body>
  <header>Nav</header>
  <main>
    <h1>Guide</h1>
    <h2>Getting Started</h2>
    <h3>Install</h3>
    <h2>API Reference</h2>
  </main>
</body>
"""


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-html-outline-toc"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_heading_outline",
        "audit_heading_hierarchy",
        "generate_toc_nav_html",
        "inject_skip_link",
    }


def test_extract_heading_outline_tree():
    res = extract_heading_outline(SAMPLE_HTML)
    assert res["count"] == 4
    assert res["tree"][0]["text"] == "Guide"
    assert len(res["tree"][0]["children"]) == 2
    assert res["tree"][0]["children"][0]["children"][0]["id"] == "install"


def test_audit_heading_hierarchy_clean():
    res = audit_heading_hierarchy(SAMPLE_HTML)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0


def test_audit_heading_hierarchy_catches_defects():
    bad = """
    <h2 id="a">Intro</h2>
    <h4 id="a">Jump</h4>
    <h3></h3>
    <h1>First</h1>
    <h1>Second</h1>
    """
    res = audit_heading_hierarchy(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "skipped-heading-level" in rules
    assert "duplicate-heading-id" in rules
    assert "empty-heading" in rules
    assert "multiple-h1" in rules
    assert res["summary"]["passed"] is False


def test_generate_toc_nav_html_zero_cdn():
    res = generate_toc_nav_html(SAMPLE_HTML, nav_label="On this page", min_level=2, max_level=3)
    out = res["html"]
    assert res["entry_count"] == 3
    assert 'aria-label="On this page"' in out
    assert 'href="#getting-started"' in out
    assert 'href="#install"' in out
    assert "<ol>" in out
    assert "https://" not in out


def test_inject_skip_link_and_idempotent():
    res = inject_skip_link(SAMPLE_HTML, target_id="main-content", label="Skip to main")
    assert res["skip_link_injected"] is True
    assert res["main_id_added"] is True
    assert 'href="#main-content"' in res["html"]
    assert 'id="main-content"' in res["html"]

    res2 = inject_skip_link(res["html"], target_id="main-content")
    assert res2["skip_link_injected"] is False
    assert res2["main_id_added"] is False


def test_handle_tool_call_and_errors():
    out = handle_tool_call("extract_heading_outline", {"html": "<h1>Hi</h1>"})
    assert out["count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="min_level"):
        generate_toc_nav_html("<h1>A</h1>", min_level=4, max_level=2)


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "audit_heading_hierarchy",
        "--args",
        json.dumps({"html": SAMPLE_HTML}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["passed"] is True
