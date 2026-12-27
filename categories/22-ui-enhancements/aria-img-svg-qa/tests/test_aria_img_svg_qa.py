import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_img_a11y,
    audit_media_a11y,
    audit_svg_a11y,
    generate_accessible_svg_tag,
    handle_tool_call,
)
from src.aria_img_svg_qa import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-aria-img-svg-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_img_a11y",
        "audit_svg_a11y",
        "audit_media_a11y",
        "generate_accessible_svg_tag",
    }


def test_audit_img_a11y_clean():
    markup = """
    <img src="chart.png" alt="Quarterly revenue grew 18 percent">
    <img src="divider.png" alt="">
    """
    res = audit_img_a11y(markup)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0
    assert res["summary"]["decorative"] == 1


def test_audit_img_a11y_flags_bad_alts():
    markup = """
    <img src="a.png">
    <img src="b.png" alt="image">
    <img src="c.png" alt="photo_final.jpg">
    <img src="d.png" alt="image of a dashboard">
    <img src="e.png" alt="Logo" aria-hidden="true">
    <a href="/home"><img src="f.png" alt=""></a>
    <img src="g.png" alt="%s">
    """ % ("x" * 140)
    res = audit_img_a11y(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert "img-missing-alt" in rules
    assert "img-generic-alt" in rules
    assert "img-filename-alt" in rules
    assert "img-redundant-prefix" in rules
    assert "img-alt-with-aria-hidden" in rules
    assert "img-empty-alt-sole-control" in rules
    assert "img-alt-too-long" in rules


def test_audit_svg_a11y_valid_and_broken():
    ok = """
    <svg aria-hidden="true"><path d="M0 0"/></svg>
    <svg role="img" aria-labelledby="t1"><title id="t1">Trend</title></svg>
    """
    assert audit_svg_a11y(ok)["summary"]["passed"] is True

    bad = """
    <svg><circle r="5"/></svg>
    <svg role="img" aria-labelledby="ghost"></svg>
    <svg aria-hidden="true" aria-label="Redundant"></svg>
    """
    res = audit_svg_a11y(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert "svg-missing-role-or-hidden" in rules
    assert "svg-missing-accessible-name" in rules
    assert "svg-dangling-labelledby" in rules
    assert "svg-hidden-but-labelled" in rules


def test_audit_media_a11y_combined():
    res = audit_media_a11y('<img src="a.png" alt="OK"><svg aria-hidden="true"></svg>')
    assert res["summary"]["passed"] is True
    assert res["summary"]["score"] == 100.0


def test_generate_accessible_svg_tag_roundtrip():
    deco = generate_accessible_svg_tag('<circle r="4"/>', decorative=True)
    assert 'aria-hidden="true"' in deco["svg"]
    assert audit_svg_a11y(deco["svg"])["summary"]["passed"] is True

    info = generate_accessible_svg_tag('<rect width="4" height="4"/>', decorative=False, title="Status box")
    assert 'role="img"' in info["svg"]
    assert audit_svg_a11y(info["svg"])["summary"]["passed"] is True


def test_handle_tool_call_and_errors():
    out = handle_tool_call("audit_media_a11y", {"html": ""})
    assert out["summary"]["passed"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})

    with pytest.raises(ValueError, match="non-empty title"):
        generate_accessible_svg_tag("<rect/>", decorative=False, title="")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "audit_svg_a11y",
        "--args",
        json.dumps({"html": '<svg role="img" aria-label="Logo"><rect/></svg>'}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["passed"] is True
