import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_landmarks_aria,
    audit_skip_link,
    extract_landmark_tree,
    generate_landmark_skeleton_html,
    handle_tool_call,
)
from src.aria_nav_landmark import main

GOOD_DOC = """
<!DOCTYPE html>
<html lang="en">
<body>
  <a href="#main">Skip to main content</a>
  <header><nav aria-label="Primary"><a href="/">Home</a></nav></header>
  <main id="main"><h1>Title</h1></main>
  <aside aria-label="Sidebar">Links</aside>
  <footer><nav aria-label="Footer"><a href="/about">About</a></nav></footer>
</body>
</html>
"""


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-aria-nav-landmark"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_landmark_tree",
        "audit_landmarks_aria",
        "audit_skip_link",
        "generate_landmark_skeleton_html",
    }


def test_extract_landmark_tree():
    tree = extract_landmark_tree(GOOD_DOC)
    roles = [l["role"] for l in tree["landmarks"]]
    assert "banner" in roles
    assert "navigation" in roles
    assert "main" in roles
    assert "complementary" in roles
    assert "contentinfo" in roles
    assert roles.count("navigation") == 2


def test_audit_landmarks_aria_clean_doc():
    res = audit_landmarks_aria(GOOD_DOC)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0
    assert res["summary"]["score"] == 100.0


def test_audit_landmarks_aria_catches_errors():
    bad = """
    <header><main role="main">A</main></header>
    <main>B</main>
    <nav></nav>
    <nav aria-label="Dup"></nav>
    <nav aria-label="Dup"></nav>
    <article><div role="banner">Bad</div></article>
    <footer>One</footer>
    <footer>Two</footer>
    """
    res = audit_landmarks_aria(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "redundant-landmark-role" in rules
    assert "main-nested-inside-landmark" in rules
    assert "multiple-main-landmarks" in rules
    assert "duplicate-landmark-missing-label" in rules
    assert "duplicate-landmark-same-label" in rules
    assert "nested-banner-or-contentinfo" in rules
    assert "multiple-contentinfo-landmarks" in rules
    assert res["summary"]["passed"] is False


def test_audit_landmarks_missing_main():
    res = audit_landmarks_aria("<div>No main here</div>")
    assert res["summary"]["passed"] is False
    assert any(i["rule"] == "missing-main-landmark" for i in res["issues"])


def test_audit_skip_link():
    ok = audit_skip_link(GOOD_DOC)
    assert ok["has_skip_link"] is True
    assert ok["valid"] is True
    assert ok["targets_main"] is True

    dangling = audit_skip_link('<a href="#ghost">Skip to content</a><main id="real"></main>')
    assert dangling["valid"] is False

    missing = audit_skip_link("<main><p>Hi</p></main>")
    assert missing["has_skip_link"] is False


def test_generate_landmark_skeleton_roundtrip():
    gen = generate_landmark_skeleton_html(title="My App", include_aside=True)
    assert "https://" not in gen["html"]
    audit = audit_landmarks_aria(gen["html"])
    skip = audit_skip_link(gen["html"])
    assert audit["summary"]["passed"] is True
    assert audit["summary"]["warnings"] == 0
    assert skip["valid"] is True
    assert skip["targets_main"] is True


def test_handle_tool_call_and_errors(capsys):
    out = handle_tool_call("extract_landmark_tree", {"html": "<main></main>"})
    assert out["count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "audit_skip_link", "--args", json.dumps({"html": GOOD_DOC})]) == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["valid"] is True
