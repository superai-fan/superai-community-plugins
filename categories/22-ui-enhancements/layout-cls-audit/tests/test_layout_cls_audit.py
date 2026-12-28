import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dynamic_slots,
    audit_html_cls,
    audit_media_dimensions,
    generate_cls_fix_suggestions,
    handle_tool_call,
)
from src.layout_cls_audit import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-layout-cls-audit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_media_dimensions",
        "audit_dynamic_slots",
        "audit_html_cls",
        "generate_cls_fix_suggestions",
    }


def test_audit_media_dimensions_pass_and_fail():
    markup = """
    <img src="ok.png" width="800" height="450" alt="OK">
    <img src="ar.png" style="aspect-ratio: 16/9;" alt="AR">
    <img src="bad.png" alt="Bad" loading="lazy" fetchpriority="high">
    <video src="v.mp4"></video>
    <iframe src="embed.html"></iframe>
    <img src="abs.png" style="position:absolute;">
    """
    res = audit_media_dimensions(markup)
    assert res["summary"]["media_elements"] == 6
    assert res["summary"]["passed"] is False
    rules = {i["rule"] for i in res["issues"]}
    assert "media-missing-dimensions" in rules
    assert "img-lazy-high-priority" in rules
    # abs.png, ok.png, ar.png should not trigger media-missing-dimensions
    missing = [i for i in res["issues"] if i["rule"] == "media-missing-dimensions"]
    assert len(missing) == 3


def test_audit_dynamic_slots():
    markup = """
    <div id="ad-top" data-slot="leaderboard"></div>
    <div class="ad-reserved" style="min-height: 250px;"></div>
    <div class="cookie-banner" role="banner"><p>We use cookies</p></div>
    <div class="toast-fixed" style="position: fixed;">Notice</div>
    """
    res = audit_dynamic_slots(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert "dynamic-slot-unreserved-empty" in rules
    assert "late-banner-no-reservation" in rules
    assert res["summary"]["passed"] is False


def test_audit_html_cls_good_document():
    good = """
    <html><head><style>@font-face { font-family: 'A'; font-display: swap; }</style></head>
    <body>
      <img src="hero.png" width="1200" height="600" alt="Hero">
      <div data-slot="sidebar" style="min-height: 200px;"></div>
    </body></html>
    """
    res = audit_html_cls(good)
    assert res["summary"]["rating"] == "good"
    assert res["summary"]["passed"] is True
    assert res["summary"]["issue_count"] == 0


def test_audit_html_cls_font_and_transition_risks():
    markup = """
    <html><head>
      <style>
        @font-face { font-family: 'Custom'; }
        .box { transition: height 0.3s ease; }
      </style>
    </head><body>
      <img src="1.png" alt="One">
      <img src="2.png" alt="Two">
      <div id="ad-1" data-ad="true"></div>
      <div id="ad-2" data-slot="hero"></div>
    </body></html>
    """
    res = audit_html_cls(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert "font-face-missing-display" in rules
    assert "layout-property-transition" in rules
    assert res["summary"]["rating"] == "poor"


def test_generate_cls_fix_suggestions():
    markup = '<img src="a.png" alt="A"><iframe src="b.html"></iframe><div data-slot="promo"></div>'
    res = generate_cls_fix_suggestions(markup)
    assert res["fix_count"] == 4
    rules = {s["rule"] for s in res["suggestions"]}
    assert "media-missing-dimensions" in rules
    assert "img-missing-decoding-hint" in rules
    assert "dynamic-slot-unreserved-empty" in rules
    joined = "\n".join(s["snippet"] for s in res["suggestions"])
    assert 'width="800" height="450"' in joined
    assert "aspect-ratio:16/9" in joined
    assert "min-height:90px" in joined


def test_handle_tool_call_and_errors():
    out = handle_tool_call("audit_html_cls", {"html": "<p>Clean</p>"})
    assert out["summary"]["passed"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    with pytest.raises(ValueError, match="html must be a string"):
        audit_media_dimensions(42)  # type: ignore[arg-type]


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "generate_cls_fix_suggestions",
        "--args",
        json.dumps({"html": "<video src='demo.mp4'></video>"}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["fix_count"] == 1
