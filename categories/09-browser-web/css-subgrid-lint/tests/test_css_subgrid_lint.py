"""Tests for superai-css-subgrid-lint."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

MODERN_UNGUARDED = """
@layer base, components;
.card { grid-template-columns: subgrid; }
.card:has(img) { padding: 0; }
@container (min-width: 400px) { .card { display: flex; } }
.hero { height: 100dvh; color: oklch(0.6 0.15 240); }
h1 { text-wrap: balance; }
"""

MODERN_GUARDED = """
.hero { height: 100vh; height: 100dvh; color: #2563eb; color: oklch(0.55 0.2 260); }
@supports (grid-template-columns: subgrid) {
  .card { grid-template-columns: subgrid; }
}
@supports selector(:has(*)) {
  .card:has(img) { padding: 0; }
}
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
    assert manifest["id"] == PLUGIN_ID == "superai-css-subgrid-lint"
    assert manifest["slug"] == "css-subgrid-lint"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_detect_modern_features() -> None:
    resp = handle_tool("detect_modern_features", {"css": MODERN_UNGUARDED})
    assert resp["ok"] is True
    ids = {f["id"] for f in resp["result"]["features"]}
    assert {"subgrid", "has_selector", "container_queries", "cascade_layers", "dynamic_viewport_units", "modern_color_fn"}.issubset(ids)


def test_audit_supports_coverage_unguarded_vs_guarded() -> None:
    bad = handle_tool("audit_supports_coverage", {"css": MODERN_UNGUARDED, "target": "conservative"})
    assert bad["ok"] is True
    assert bad["result"]["coverage_ratio"] == 0.0
    assert bad["result"]["score"] < 40

    good = handle_tool("audit_supports_coverage", {"css": MODERN_GUARDED, "target": "conservative"})
    assert good["ok"] is True
    assert good["result"]["coverage_ratio"] == 1.0
    assert good["result"]["score"] == 100


def test_modern_target_is_more_lenient() -> None:
    cons = handle_tool("audit_supports_coverage", {"css": MODERN_UNGUARDED, "target": "conservative"})
    mod = handle_tool("audit_supports_coverage", {"css": MODERN_UNGUARDED, "target": "modern"})
    assert mod["result"]["score"] > cons["result"]["score"]


def test_suggest_fallbacks() -> None:
    resp = handle_tool("suggest_fallbacks", {"css": MODERN_UNGUARDED, "target": "conservative"})
    assert resp["ok"] is True
    assert resp["result"]["suggestion_count"] >= 4
    feats = {s["feature"] for s in resp["result"]["suggestions"]}
    assert "subgrid" in feats and "has_selector" in feats


def test_list_feature_catalog() -> None:
    resp = handle_tool("list_feature_catalog", {})
    assert resp["ok"] is True
    assert resp["result"]["feature_count"] >= 7


def test_subgrid_lint_summary_empty_css() -> None:
    resp = handle_tool("subgrid_lint_summary", {"css": ".plain { color: black; }"})
    assert resp["ok"] is True
    assert resp["result"]["score"] == 100
    assert resp["result"]["feature_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("detect_modern_features", {"css": 123})["ok"] is False
    assert handle_tool("audit_supports_coverage", {"css": MODERN_GUARDED, "target": "ie6"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "subgrid_lint_summary", "--args", json.dumps({"css": MODERN_GUARDED})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "subgrid_lint_summary", "--args", "{bad"]) == 1
