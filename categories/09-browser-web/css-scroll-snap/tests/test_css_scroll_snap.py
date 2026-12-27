"""Tests for superai-css-scroll-snap."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

BAD_CSS = """
html { scroll-snap-type: y mandatory; scroll-behavior: smooth; }
.wrapper { overflow: hidden; }
.sticky-bar { position: sticky; }
.header { position: sticky; top: 0; }
.drawer-body { overflow-y: auto; -webkit-overflow-scrolling: touch; }
.carousel { scroll-snap-type: x mandatory; }
"""

GOOD_CSS = """
html { scroll-padding-top: 64px; }
.header { position: sticky; top: 0; }
.carousel { scroll-snap-type: x mandatory; overflow-x: auto; scroll-padding: 16px; }
.slide { scroll-snap-align: start; }
.modal-body { overflow-y: auto; overscroll-behavior: contain; }
"""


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
    assert manifest["id"] == PLUGIN_ID == "superai-css-scroll-snap"
    assert manifest["slug"] == "css-scroll-snap"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_scroll_rules() -> None:
    resp = handle_tool("extract_scroll_rules", {"css": GOOD_CSS})
    assert resp["ok"] is True
    assert resp["result"]["scroll_rule_count"] == 5


def test_audit_scroll_snap_bad_and_good() -> None:
    good = handle_tool("audit_scroll_snap", {"css": GOOD_CSS})
    assert good["ok"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_scroll_snap", {"css": BAD_CSS})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "root_mandatory_snap_hazard" in codes
    assert "missing_scroll_padding_top" in codes
    assert "snap_missing_overflow_scroll" in codes
    assert "snap_container_without_align_children" in codes


def test_audit_sticky_traps() -> None:
    good = handle_tool("audit_sticky_traps", {"css": GOOD_CSS})
    assert good["ok"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_sticky_traps", {"css": BAD_CSS})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "sticky_missing_offset" in codes
    assert "sticky_ancestor_overflow_hidden_risk" in codes
    assert "sticky_missing_scroll_padding_top" in codes


def test_audit_overscroll_behavior() -> None:
    good = handle_tool("audit_overscroll_behavior", {"css": GOOD_CSS})
    assert good["ok"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_overscroll_behavior", {"css": BAD_CSS})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "missing_overscroll_contain" in codes
    assert "legacy_webkit_overflow_scrolling" in codes
    assert "global_smooth_scroll_note" in codes


def test_scroll_snap_summary() -> None:
    good = handle_tool("scroll_snap_summary", {"css": GOOD_CSS})
    assert good["ok"] is True
    assert good["result"]["overall_score"] == 100

    bad = handle_tool("scroll_snap_summary", {"css": BAD_CSS})
    assert bad["ok"] is True
    assert bad["result"]["overall_score"] < 60
    assert len(bad["result"]["recommendations"]) == 4


def test_empty_css_edge_case() -> None:
    resp = handle_tool("scroll_snap_summary", {"css": ".plain { color: #111; }"})
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_scroll_rules", {"css": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "scroll_snap_summary", "--args", json.dumps({"css": GOOD_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "scroll_snap_summary", "--args", "{bad"]) == 1
