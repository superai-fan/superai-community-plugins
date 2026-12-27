"""Tests for superai-css-color-tokens."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

SAMPLE_CSS = """
:root { --brand: #112233; }
/* comment color #abcdef should be ignored */
.btn-primary { background: #2563eb; color: #ffffff; border-color: rgb(36, 98, 234); }
.btn-alt { background: #2664ea; color: hsl(0, 0%, 99%); }
.link { color: var(--brand); background-color: #fff; }
.badge { color: #0f172a; background: rgba(241, 245, 249, 0.9); }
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
    assert manifest["id"] == PLUGIN_ID == "superai-css-color-tokens"
    assert manifest["slug"] == "css-color-tokens"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_css_colors_ignores_comments_and_custom_props() -> None:
    resp = handle_tool("extract_css_colors", {"css": SAMPLE_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    normalized = {c["normalized"] for c in res["colors"]}
    assert "#abcdef" not in normalized
    assert "#112233" not in normalized
    assert "#2563eb" in normalized
    assert "#ffffff" in normalized
    assert res["total_occurrences"] == 8


def test_cluster_similar_colors_merges_near_duplicates() -> None:
    resp = handle_tool("cluster_similar_colors", {"css": SAMPLE_CSS, "distance_threshold": 15.0})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["drift_cluster_count"] >= 2
    assert res["cluster_count"] < res["unique_color_count"]


def test_propose_color_tokens_generates_root_css() -> None:
    resp = handle_tool("propose_color_tokens", {"css": SAMPLE_CSS, "prefix": "ui", "distance_threshold": 15.0})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["reduction_count"] >= 2
    assert res["root_css"].startswith(":root {")
    assert all(t["token"].startswith("--ui-") for t in res["tokens"])
    assert "#2563eb" in res["alias_map"]


def test_check_color_contrast_wcag() -> None:
    resp = handle_tool(
        "check_color_contrast",
        {
            "pairs": [
                {"fg": "#0f172a", "bg": "#ffffff"},
                {"fg": "#94a3b8", "bg": "#ffffff"},
                {"fg": "rgb(255, 255, 255)", "bg": "hsl(221, 83%, 53%)"},
            ]
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["pair_count"] == 3
    assert res["results"][0]["aaa_normal"] is True
    assert res["results"][1]["aa_normal"] is False
    assert res["results"][2]["aa_normal"] is True


def test_color_tokens_summary_includes_contrast_notes() -> None:
    resp = handle_tool("color_tokens_summary", {"css": SAMPLE_CSS, "distance_threshold": 15.0})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["drift_cluster_count"] >= 2
    assert res["consolidation_ratio"] > 0
    assert len(res["contrast_notes"]) == res["proposed_token_count"]
    assert len(res["recommendations"]) >= 1


def test_empty_css_edge_case() -> None:
    resp = handle_tool("color_tokens_summary", {"css": ".box { padding: 8px; }"})
    assert resp["ok"] is True
    assert resp["result"]["unique_color_count"] == 0
    assert resp["result"]["consolidation_ratio"] == 0.0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("extract_css_colors", {"css": 99})["ok"] is False
    assert handle_tool("cluster_similar_colors", {"css": SAMPLE_CSS, "distance_threshold": -5})["ok"] is False
    assert handle_tool("check_color_contrast", {"pairs": [{"fg": "not-a-color", "bg": "#fff"}]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "extract_css_colors", "--args", json.dumps({"css": "p{color:#000}"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "extract_css_colors", "--args", "{invalid"]) == 1
