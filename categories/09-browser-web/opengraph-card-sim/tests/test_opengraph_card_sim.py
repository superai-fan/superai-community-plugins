"""Tests for opengraph-card-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import opengraph_card_sim as mod

GOOD_HTML = """
<html><head>
  <title>Fallback Title</title>
  <meta name="theme-color" content="#0f172a" />
  <link rel="icon" href="https://example.com/favicon.ico" />
  <meta property="og:title" content="SuperAI Offline Card Preview Guide" />
  <meta property="og:description" content="Simulate social link previews cleanly across X, Slack, Discord, and LinkedIn." />
  <meta property="og:url" content="https://example.com/card-guide" />
  <meta property="og:image" content="https://cdn.example.com/card.png" />
  <meta property="og:image:alt" content="Card preview diagram" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta name="twitter:card" content="summary_large_image" />
</head></html>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-opengraph-card-sim"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_card_meta() -> None:
    meta = mod.extract_card_meta(GOOD_HTML)
    assert meta["title"] == "Fallback Title"
    assert meta["theme_color"] == "#0f172a"
    assert meta["opengraph"]["og:image:width"] == "1200"
    assert meta["twitter"]["twitter:card"] == "summary_large_image"


def test_simulate_platform_previews_truncation_and_fallback() -> None:
    long_title = "A" * 100
    html = f"<html><head><title>{long_title}</title><meta property='og:image' content='https://cdn.example.com/tall.png'><meta property='og:image:width' content='400'><meta property='og:image:height' content='1000'></head></html>"
    res = mod.simulate_platform_previews(html=html, platforms=["x_twitter", "linkedin"])
    assert res["resolved"]["title_source"] == "title_tag"
    assert res["platforms"]["x_twitter"]["title_truncated"] is True
    assert res["platforms"]["linkedin"]["title_truncated"] is False
    assert "tall_crop_risk" in res["platforms"]["x_twitter"]["warnings"]
    assert "implicit_twitter_card" in res["platforms"]["x_twitter"]["warnings"]


def test_audit_card_readiness_good_and_bad() -> None:
    good = mod.audit_card_readiness(html=GOOD_HTML)
    assert good["score"] == 100
    assert good["grade"] == "A"

    bad_html = "<html><head><meta property='og:image' content='/rel.png'><meta name='twitter:card' content='weird'></head></html>"
    bad = mod.audit_card_readiness(html=bad_html)
    codes = {f["code"] for f in bad["findings"]}
    assert {"missing_title", "relative_image_url", "invalid_twitter_card"}.issubset(codes)
    assert bad["score"] < 40


def test_generate_social_meta_tags_roundtrip() -> None:
    gen = mod.generate_social_meta_tags(
        title="Release Notes",
        description="Complete offline release overview.",
        url="https://example.com/releases",
        image="https://cdn.example.com/release.png",
        image_alt="Release banner",
        image_width=1200,
        image_height=630,
        theme_color="#112233",
    )
    assert gen["audit_score"] == 100
    assert 'property="og:image:width" content="1200"' in gen["html_snippet"]
    assert 'name="theme-color" content="#112233"' in gen["html_snippet"]


def test_compare_card_variants() -> None:
    bare = "<html><head><title>Short</title></head></html>"
    cmp = mod.compare_card_variants(bare, GOOD_HTML)
    assert cmp["winner"] == "variant_b"
    assert cmp["score_delta"] > 0


def test_meta_dict_input_mode() -> None:
    res = mod.audit_card_readiness(meta={"title": "Demo", "opengraph": {"og:url": "https://example.com/"}})
    assert res["resolved"]["title"] == "Demo"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("simulate_platform_previews", {})["ok"] is False
    assert mod.handle_tool("generate_social_meta_tags", {"title": "", "description": "d", "url": "https://example.com"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html": GOOD_HTML})
    assert mod.main(["--tool", "audit_card_readiness", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
