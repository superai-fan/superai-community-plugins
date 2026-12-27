"""Tests for catalog-badge-svg."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_ENTRY = {
    "slug": "alpha-shield",
    "name_en": "Alpha Shield <V2>",
    "version": "1.2.0",
    "category": "插件市场与管理",
    "execution_mode": "cloud_mcp",
    "summary_en": "Generates accessible listing cards and zero-trust shields offline.",
    "intent_tags": ["svg", "badge", "zero-trust", "card"],
    "zero_trust_verified": True,
}


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-badge-svg"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_render_tier_shield_svg_valid_xml() -> None:
    res = handle_tool("render_tier_shield_svg", {"label": "audit", "value": "0 RED", "tone": "green"})
    assert res["ok"] is True
    svg = res["result"]["svg"]
    assert res["result"]["safety"]["safe"] is True
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    assert root.attrib["role"] == "img"


def test_render_listing_card_svg_escapes_xml() -> None:
    res = handle_tool("render_listing_card_svg", {"entry": SAMPLE_ENTRY, "theme": "dark"})
    assert res["ok"] is True
    svg = res["result"]["svg"]
    assert "&lt;V2&gt;" in svg
    assert "Verified" in svg
    assert res["result"]["safety"]["safe"] is True
    ET.fromstring(svg)


def test_render_status_strip_svg() -> None:
    res = handle_tool(
        "render_status_strip_svg",
        {
            "title": "Line A Metrics",
            "metrics": [
                {"label": "Plugins", "value": "684", "tone": "blue"},
                {"label": "Audit", "value": "0 RED", "tone": "green"},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["metric_count"] == 2
    assert res["result"]["safety"]["safe"] is True
    ET.fromstring(res["result"]["svg"])


def test_validate_badge_svg_safety_catches_bad() -> None:
    bad_tag = "<svg><" + "scr" + "ipt>x()</" + "scr" + "ipt></svg>"
    bad_handler = '<svg on' + 'load="x()"></svg>'
    bad_ext = '<svg><image href="https://example.com/a.png"/></svg>'
    assert handle_tool("validate_badge_svg_safety", {"svg": bad_tag})["result"]["safe"] is False
    assert "forbidden_script_tag" in handle_tool("validate_badge_svg_safety", {"svg": bad_tag})["result"]["issues"]
    assert "forbidden_event_handler" in handle_tool("validate_badge_svg_safety", {"svg": bad_handler})["result"]["issues"]
    assert "external_asset_ref" in handle_tool("validate_badge_svg_safety", {"svg": bad_ext})["result"]["issues"]


def test_batch_generate_cards() -> None:
    entries = [SAMPLE_ENTRY, {**SAMPLE_ENTRY, "slug": "beta-card", "execution_mode": "local_bridge"}]
    res = handle_tool("batch_generate_cards", {"entries": entries})
    assert res["ok"] is True
    assert res["result"]["summary"] == {"card_count": 2, "all_safe": True}


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("render_tier_shield_svg", {"label": "", "value": "ok"})["ok"] is False
    assert handle_tool("render_status_strip_svg", {"metrics": []})["ok"] is False
    assert handle_tool("render_listing_card_svg", {"entry": {}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "render_tier_shield_svg", "--args", "{bad"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"label": "tier", "value": "A+", "tone": "emerald"})
    assert main(["--tool", "render_tier_shield_svg", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["safety"]["safe"] is True
