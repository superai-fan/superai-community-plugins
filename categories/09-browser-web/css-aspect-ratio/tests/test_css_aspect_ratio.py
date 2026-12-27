"""Tests for superai-css-aspect-ratio."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

BAD_HTML = '<img src="https://cdn.example.com/a.webp" alt="A"><video src="https://cdn.example.com/v.mp4" width="640"></video>'
GOOD_HTML = '<img src="https://cdn.example.com/a.webp" width="1280" height="720" alt="A"><video style="aspect-ratio: 16 / 9"></video>'

BAD_CSS = """
.hero-img { aspect-ratio: 16 / 9; width: 100%; height: 400px; }
.bad-zero { aspect-ratio: 0 / 9; }
.bad-val { aspect-ratio: wide; }
.hack-box { position: relative; padding-top: 56.25%; }
"""

GOOD_CSS = ".card-media { aspect-ratio: 16 / 9; width: 100%; object-fit: cover; }"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-css-aspect-ratio"
    assert manifest["slug"] == "css-aspect-ratio"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_audit_html_media_sizing_bad_and_good() -> None:
    good = handle_tool("audit_html_media_sizing", {"html": GOOD_HTML})
    assert good["ok"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_html_media_sizing", {"html": BAD_HTML})
    assert bad["ok"] is True
    assert bad["result"]["media_count"] == 2
    assert bad["result"]["finding_count"] == 2
    assert bad["result"]["score"] < 80


def test_audit_css_aspect_ratios_flags_issues() -> None:
    good = handle_tool("audit_css_aspect_ratios", {"css": GOOD_CSS})
    assert good["ok"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_css_aspect_ratios", {"css": BAD_CSS})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "fixed_box_overrides_ratio" in codes
    assert "missing_object_fit" in codes
    assert "zero_aspect_ratio" in codes
    assert "invalid_aspect_ratio" in codes
    assert "legacy_padding_ratio_hack" in codes


def test_calculate_ratio_box() -> None:
    resp = handle_tool("calculate_ratio_box", {"width": 1920, "height": 1080, "target_width": 640})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["simplified_ratio"] == "16 / 9"
    assert res["reserved_height"] == 360.0
    assert res["padding_top_percent"] == "56.25%"


def test_suggest_cls_fixes() -> None:
    resp = handle_tool("suggest_cls_fixes", {"html": BAD_HTML, "css": BAD_CSS})
    assert resp["ok"] is True
    assert resp["result"]["fix_count"] >= 4


def test_aspect_ratio_summary() -> None:
    good = handle_tool("aspect_ratio_summary", {"html": GOOD_HTML, "css": GOOD_CSS})
    assert good["ok"] is True
    assert good["result"]["cls_risk"] == "low"
    assert good["result"]["overall_score"] == 100

    bad = handle_tool("aspect_ratio_summary", {"html": BAD_HTML, "css": BAD_CSS})
    assert bad["ok"] is True
    assert bad["result"]["overall_score"] < 70
    assert bad["result"]["cls_risk"] in {"medium", "high"}


def test_empty_inputs_edge_case() -> None:
    resp = handle_tool("aspect_ratio_summary", {})
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_html_media_sizing", {"html": 42})["ok"] is False
    assert handle_tool("calculate_ratio_box", {"width": 0, "height": 10})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "calculate_ratio_box", "--args", json.dumps({"width": 800, "height": 600})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "calculate_ratio_box", "--args", "bad"]) == 1
