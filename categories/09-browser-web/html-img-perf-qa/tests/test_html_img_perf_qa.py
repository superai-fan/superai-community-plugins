"""Tests for html-img-perf-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import html_img_perf_qa as mod

GOOD_HTML = """
<picture>
  <source srcset="https://cdn.example.com/hero.avif" type="image/avif" />
  <img src="https://cdn.example.com/hero.webp" width="1200" height="630" alt="Hero banner" fetchpriority="high" decoding="sync" />
</picture>
<img src="https://cdn.example.com/thumb.webp" width="320" height="240" alt="Thumbnail" loading="lazy" decoding="async" />
"""

BAD_HTML = """
<img src="https://cdn.example.com/hero.jpg" loading="lazy" srcset="https://cdn.example.com/hero-400.jpg 400w" />
<img src="https://cdn.example.com/pic.png" />
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-html-img-perf-qa"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_image_elements_picture_source() -> None:
    ext = mod.extract_image_elements(GOOD_HTML)
    assert ext["image_count"] == 2
    assert ext["picture_count"] == 1
    assert ext["images"][0]["in_picture"] is True


def test_audit_image_perf_good_and_bad() -> None:
    good = mod.audit_image_perf(GOOD_HTML)
    assert good["score"] == 100
    assert good["grade"] == "A"

    bad = mod.audit_image_perf(BAD_HTML)
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "missing_dimensions",
        "hero_lazy_loaded",
        "srcset_missing_sizes",
        "missing_alt",
    }.issubset(codes)
    assert bad["score"] < 40


def test_check_modern_formats() -> None:
    fmt = mod.check_modern_formats(GOOD_HTML)
    assert fmt["modern_share_pct"] == 100.0
    bad_fmt = mod.check_modern_formats(BAD_HTML)
    assert bad_fmt["legacy_count"] == 2


def test_generate_optimized_img() -> None:
    hero = mod.generate_optimized_img("https://cdn.example.com/h.webp", 1200, 630, "Hero", is_hero=True)
    assert 'fetchpriority="high"' in hero["html"]
    assert hero["audit"]["score"] == 100

    card = mod.generate_optimized_img("https://cdn.example.com/c.webp", 400, 300, "Card", is_hero=False)
    assert 'loading="lazy"' in card["html"]
    assert 'decoding="async"' in card["html"]


def test_summarize_image_metrics() -> None:
    m = mod.summarize_image_metrics(GOOD_HTML)
    assert m["dimensions_pct"] == 100.0
    assert m["alt_pct"] == 100.0
    assert m["lazy_pct"] == 50.0


def test_empty_html_metrics() -> None:
    m = mod.summarize_image_metrics("<p>No images</p>")
    assert m["image_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("generate_optimized_img", {"src": "", "width": 0, "height": 10, "alt": "x"})["ok"] is False
    assert mod.handle_tool("audit_image_perf", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html": GOOD_HTML})
    assert mod.main(["--tool", "audit_image_perf", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
