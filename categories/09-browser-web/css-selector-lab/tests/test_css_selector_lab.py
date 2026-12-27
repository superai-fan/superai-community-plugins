"""Tests for css-selector-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import css_selector_lab as mod

SAMPLE_HTML = """
<div id="app" class="container theme-dark">
  <header><h1>Title</h1></header>
  <ul class="nav-list">
    <li class="item active" data-role="primary"><a href="https://example.com/a">Home</a></li>
    <li class="item" data-role="secondary"><a href="https://example.com/b">Docs</a></li>
    <li class="item disabled" disabled><span>Legacy</span></li>
  </ul>
  <p class="note">First note</p>
  <p class="note highlight">Second note</p>
</div>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-css-selector-lab"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_selector_combinators_and_specificity() -> None:
    parsed = mod.parse_selector("div#app > ul.nav-list li.item[data-role='primary'], a::after")
    assert parsed["count"] == 2
    first = parsed["selectors"][0]
    assert first["depth"] == 3
    assert first["specificity"] == [1, 3, 3]
    second = parsed["selectors"][1]
    assert second["specificity"] == [0, 0, 2]


def test_calculate_specificity_where_is_not() -> None:
    res = mod.calculate_specificity([
        ":where(#app .card) p",
        ":is(#app, .card) p",
        "p:not(.muted)",
        "*",
    ])
    ranked = {item["selector"]: item["specificity"] for item in res["ranked"]}
    assert ranked[":where(#app .card) p"] == [0, 0, 1]
    assert ranked[":is(#app, .card) p"] == [1, 0, 1]
    assert ranked["p:not(.muted)"] == [0, 1, 1]
    assert ranked["*"] == [0, 0, 0]
    assert res["highest"]["selector"] == ":is(#app, .card) p"


def test_match_selector_combinators_and_attributes() -> None:
    m1 = mod.match_selector("#app > ul.nav-list > li.active a[href^='https://example.com/']", SAMPLE_HTML)
    assert m1["match_count"] == 1
    assert m1["matches"][0]["text"] == "Home"

    m2 = mod.match_selector("header + ul li ~ li.disabled", SAMPLE_HTML)
    assert m2["match_count"] == 1
    assert m2["matches"][0]["tag"] == "li"


def test_match_selector_pseudo_classes() -> None:
    first = mod.match_selector("ul li:first-child", SAMPLE_HTML)
    assert first["match_count"] == 1
    assert "active" in first["matches"][0]["classes"]

    even = mod.match_selector("ul li:nth-child(even)", SAMPLE_HTML)
    assert even["match_count"] == 1
    assert even["matches"][0]["attrs"]["data-role"] == "secondary"

    neg = mod.match_selector("ul li:not(.disabled)", SAMPLE_HTML)
    assert neg["match_count"] == 2


def test_audit_stylesheet_detects_issues_and_unused() -> None:
    css = """
    div#app { color: black; }
    .note { color: gray; }
    .note { font-size: 14px; }
    .ghost-class { display: none; }
    #app ul.nav-list li.item a span b { color: red !important; }
    """
    audit = mod.audit_stylesheet(css, html=SAMPLE_HTML, max_depth=4)
    assert len(audit["duplicates"]) == 1
    assert audit["duplicates"][0]["selector"] == ".note"
    assert len(audit["over_qualified"]) >= 1
    assert len(audit["deep_selectors"]) == 1
    assert len(audit["important_declarations"]) == 1
    assert ".ghost-class" in audit["unused_selectors"]
    assert audit["score"] < 80


def test_resolve_cascade_winner_specificity_order_important() -> None:
    css = """
    p.note { color: blue; font-size: 12px; }
    p.note.highlight { color: green; }
    p { font-size: 18px !important; }
    .note { border: 1px solid gray; }
    .note { border: 2px solid black; }
    """
    res = mod.resolve_cascade_winner(SAMPLE_HTML, css=css, target_selector="p.highlight")
    assert res["element_count"] == 1
    comp = res["elements"][0]["computed"]
    assert comp["color"]["value"] == "green"
    assert comp["font-size"]["value"] == "18px"
    assert comp["font-size"]["important"] is True
    assert comp["border"]["value"] == "2px solid black"


def test_resolve_cascade_winner_structured_rules() -> None:
    res = mod.resolve_cascade_winner(
        SAMPLE_HTML,
        rules=[
            {"selector": ".item", "declarations": {"color": "gray"}, "order": 1},
            {"selector": "#app .item.active", "declarations": {"color": "navy"}, "order": 2},
        ],
        target_selector="li.active",
    )
    assert res["elements"][0]["computed"]["color"]["value"] == "navy"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_selector", {"selector": ""})["ok"] is False
    assert mod.handle_tool("parse_selector", {"selector": "div[unclosed"})["ok"] is False
    assert mod.handle_tool("calculate_specificity", {"selectors": []})["ok"] is False
    assert mod.handle_tool("resolve_cascade_winner", {"html": SAMPLE_HTML})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"selectors": ["#x", ".x", "div"]})
    assert mod.main(["--tool", "calculate_specificity", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["highest"]["selector"] == "#x"
