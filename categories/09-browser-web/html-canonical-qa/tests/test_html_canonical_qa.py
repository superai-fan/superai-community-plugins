"""Tests for superai-html-canonical-qa."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

GOOD_PAGES = [
    {
        "url": "https://example.com/en/",
        "locale": "en",
        "canonical": "https://example.com/en/",
        "alternates": {
            "en": "https://example.com/en/",
            "zh": "https://example.com/zh/",
            "x-default": "https://example.com/en/",
        },
        "robots": "index, follow",
    },
    {
        "url": "https://example.com/zh/",
        "locale": "zh",
        "canonical": "https://example.com/zh/",
        "alternates": {
            "en": "https://example.com/en/",
            "zh": "https://example.com/zh/",
            "x-default": "https://example.com/en/",
        },
        "robots": "index, follow",
    },
]

BAD_PAGES = [
    {
        "url": "https://example.com/en/",
        "locale": "en",
        "canonical": "https://example.com/zh/",
        "alternates": {"en": "https://example.com/en/", "zh": "https://example.com/zh/"},
        "robots": "noindex, follow",
    },
    {
        "url": "https://example.com/zh/",
        "locale": "zh",
        "canonical": "http://example.com/zh/",
        "alternates": {"zh": "https://example.com/zh/"},
    },
    {
        "url": "https://example.com/en-dup/",
        "locale": "en",
        "canonical": "https://example.com/en/",
    },
    {
        "url": "https://example.com/blog/p1",
        "canonical": "https://example.com/blog/p1",
        "next": "https://example.com/blog/p2",
    },
    {
        "url": "https://example.com/blog/p2",
        "canonical": "https://example.com/blog/p1",
        "prev": "https://example.com/blog/p1",
        "next": "https://example.com/blog/p2",
    },
]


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
    assert manifest["id"] == PLUGIN_ID == "superai-html-canonical-qa"
    assert manifest["slug"] == "html-canonical-qa"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_audit_canonical_matrix() -> None:
    assert handle_tool("audit_canonical_matrix", {"pages": GOOD_PAGES})["result"]["score"] == 100
    bad = handle_tool("audit_canonical_matrix", {"pages": BAD_PAGES})["result"]
    codes = {f["code"] for f in bad["findings"]}
    assert "cross_locale_canonical" in codes
    assert "canonical_scheme_downgrade" in codes


def test_audit_hreflang_reciprocity() -> None:
    assert handle_tool("audit_hreflang_reciprocity", {"pages": GOOD_PAGES})["result"]["score"] == 100
    bad = handle_tool("audit_hreflang_reciprocity", {"pages": BAD_PAGES})["result"]
    codes = {f["code"] for f in bad["findings"]}
    assert "non_reciprocal_hreflang" in codes
    assert "missing_x_default" in codes


def test_audit_robots_conflicts() -> None:
    assert handle_tool("audit_robots_conflicts", {"pages": GOOD_PAGES})["result"]["score"] == 100
    bad = handle_tool("audit_robots_conflicts", {"pages": BAD_PAGES})["result"]
    codes = {f["code"] for f in bad["findings"]}
    assert "noindex_canonical_target" in codes
    assert "noindex_hreflang_target" in codes


def test_audit_pagination_links() -> None:
    bad = handle_tool("audit_pagination_links", {"pages": BAD_PAGES})["result"]
    codes = {f["code"] for f in bad["findings"]}
    assert "pagination_self_loop" in codes
    assert "paginated_page_canonical_to_prev" in codes


def test_canonical_matrix_summary() -> None:
    good = handle_tool("canonical_matrix_summary", {"pages": GOOD_PAGES})
    assert good["ok"] is True
    assert good["result"]["overall_score"] == 100

    bad = handle_tool("canonical_matrix_summary", {"pages": BAD_PAGES})
    assert bad["ok"] is True
    assert bad["result"]["overall_score"] < 70


def test_empty_pages_edge_case() -> None:
    resp = handle_tool("canonical_matrix_summary", {"pages": []})
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_canonical_matrix", {"pages": "bad"})["ok"] is False
    assert handle_tool("audit_canonical_matrix", {"pages": [{}]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "canonical_matrix_summary", "--args", json.dumps({"pages": GOOD_PAGES})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "canonical_matrix_summary", "--args", "{bad"]) == 1
