"""Tests for superai-http-client-hints."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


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
    assert manifest["id"] == PLUGIN_ID == "superai-http-client-hints"
    assert manifest["slug"] == "http-client-hints"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_client_hints() -> None:
    resp = handle_tool(
        "parse_client_hints",
        {
            "accept_ch": "Sec-CH-UA-Mobile, sec-ch-ua-mobile, Sec-CH-Prefers-Color-Scheme",
            "critical_ch": "Sec-CH-Prefers-Color-Scheme",
            "vary": "Sec-CH-UA-Mobile",
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["accept_ch"] == ["sec-ch-ua-mobile", "sec-ch-prefers-color-scheme"]


def test_audit_hint_entropy_low_and_high() -> None:
    low = handle_tool("audit_hint_entropy", {"accept_ch": "Sec-CH-UA-Mobile, Sec-CH-Prefers-Color-Scheme"})
    assert low["ok"] is True
    assert low["result"]["score"] == 100
    assert low["result"]["total_entropy_bits"] == 2.0

    high = handle_tool(
        "audit_hint_entropy",
        {"accept_ch": "Sec-CH-UA-Full-Version-List, Sec-CH-UA-Model, Viewport-Width"},
    )
    assert high["ok"] is True
    codes = {f["code"] for f in high["result"]["findings"]}
    assert "high_entropy_hint" in codes
    assert "deprecated_client_hint" in codes
    assert "entropy_budget_exceeded" in codes


def test_audit_critical_ch_issues() -> None:
    resp = handle_tool(
        "audit_critical_ch",
        {
            "accept_ch": "Sec-CH-UA-Mobile",
            "critical_ch": "Sec-CH-UA-Model",
            "vary": "",
            "is_https": False,
        },
    )
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "client_hints_require_https" in codes
    assert "critical_ch_not_in_accept_ch" in codes
    assert "high_entropy_critical_ch" in codes
    assert "missing_vary_for_hints" in codes


def test_list_hint_catalog() -> None:
    resp = handle_tool("list_hint_catalog", {})
    assert resp["ok"] is True
    assert resp["result"]["hint_count"] >= 15


def test_client_hints_summary() -> None:
    good = handle_tool(
        "client_hints_summary",
        {
            "accept_ch": "Sec-CH-UA-Mobile, Sec-CH-Prefers-Color-Scheme",
            "critical_ch": "Sec-CH-Prefers-Color-Scheme",
            "vary": "Sec-CH-UA-Mobile, Sec-CH-Prefers-Color-Scheme",
        },
    )
    assert good["ok"] is True
    assert good["result"]["overall_score"] == 100


def test_empty_headers_edge_case() -> None:
    resp = handle_tool("client_hints_summary", {})
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_hint_entropy", {"accept_ch": 123})["ok"] is False
    assert handle_tool("audit_hint_entropy", {"accept_ch": "Save-Data", "max_entropy_bits": 0})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "list_hint_catalog", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "list_hint_catalog", "--args", "{bad"]) == 1
