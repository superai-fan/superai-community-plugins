"""Tests for superai-css-zindex-audit."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

MESSY_CSS = """
.card { transform: translateZ(0); opacity: 0.95; }
.isolated { isolation: isolate; }
.header { position: sticky; top: 0; z-index: 1000; }
.modal { position: fixed; z-index: 99999 !important; }
.toast { position: fixed; z-index: 1000; }
.bg-layer { z-index: -1; }
.unpos { display: block; z-index: 50; }
"""

CLEAN_CSS = """
.header { position: sticky; z-index: var(--z-sticky); }
.modal { position: fixed; z-index: var(--z-modal); }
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
    assert manifest["id"] == PLUGIN_ID == "superai-css-zindex-audit"
    assert manifest["slug"] == "css-zindex-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_zindex_rules() -> None:
    resp = handle_tool("extract_zindex_rules", {"css": MESSY_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["zindex_rule_count"] == 5
    assert res["unique_numeric_values"] == [-1, 50, 1000, 99999]


def test_audit_zindex_conflicts_flags_all_issues() -> None:
    resp = handle_tool("audit_zindex_conflicts", {"css": MESSY_CSS})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "important_zindex" in codes
    assert "magic_high_zindex" in codes
    assert "negative_zindex" in codes
    assert "zindex_without_position" in codes
    assert "duplicate_high_zindex" in codes
    assert resp["result"]["score"] < 50


def test_detect_stacking_traps() -> None:
    resp = handle_tool("detect_stacking_traps", {"css": MESSY_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["stacking_trap_count"] == 2
    by_sel = {t["selector"]: t for t in res["traps"]}
    assert by_sel[".card"]["risk"] == "medium"
    assert by_sel[".isolated"]["explicit_isolation"] is True


def test_propose_zindex_scale() -> None:
    resp = handle_tool("propose_zindex_scale", {"css": MESSY_CSS, "prefix": "layer"})
    assert resp["ok"] is True
    res = resp["result"]
    assert "--layer-below: -1;" in res["root_css"]
    assert "--layer-modal: 50;" in res["root_css"]
    assert res["value_map"]["-1"] == "var(--layer-below)"
    assert len(res["selector_plan"]) == 5


def test_zindex_audit_summary_clean_vs_messy() -> None:
    clean = handle_tool("zindex_audit_summary", {"css": CLEAN_CSS})
    assert clean["ok"] is True
    assert clean["result"]["overall_score"] == 100
    assert clean["result"]["recommendations"] == []

    messy = handle_tool("zindex_audit_summary", {"css": MESSY_CSS})
    assert messy["ok"] is True
    assert messy["result"]["overall_score"] < 50
    assert len(messy["result"]["recommendations"]) >= 3


def test_empty_css_edge_case() -> None:
    resp = handle_tool("zindex_audit_summary", {"css": "p { margin: 0; }"})
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_zindex_rules", {"css": []})["ok"] is False
    assert handle_tool("audit_zindex_conflicts", {"css": MESSY_CSS, "magic_threshold": 0})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_zindex_conflicts", "--args", json.dumps({"css": CLEAN_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "audit_zindex_conflicts", "--args", "bad-json"]) == 1
