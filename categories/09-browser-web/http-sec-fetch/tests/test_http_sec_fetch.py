"""Tests for superai-http-sec-fetch."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-http-sec-fetch"
    assert manifest["slug"] == "http-sec-fetch"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_evaluate_same_origin_and_cross_site() -> None:
    ok = handle_tool(
        "evaluate_sec_fetch",
        {"headers": {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"}, "method": "POST"},
    )
    assert ok["ok"] is True
    assert ok["result"]["decision"] == "allow"

    blocked = handle_tool(
        "evaluate_sec_fetch",
        {"headers": {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"}, "method": "POST"},
    )
    assert blocked["ok"] is True
    assert blocked["result"]["decision"] == "deny"
    assert blocked["result"]["status_code"] == 403


def test_evaluate_safe_navigation_and_allowlist() -> None:
    nav = handle_tool(
        "evaluate_sec_fetch",
        {
            "method": "GET",
            "headers": {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"},
        },
    )
    assert nav["result"]["decision"] == "allow"

    cb = handle_tool(
        "evaluate_sec_fetch",
        {
            "method": "POST",
            "path": "/oauth/callback",
            "allow_paths": ["/oauth/callback"],
            "headers": {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"},
        },
    )
    assert cb["result"]["decision"] == "allow"
    assert cb["result"]["rule"] == "explicit_path_allowlist"


def test_evaluate_strict_and_public_get_profiles() -> None:
    strict_ss = handle_tool(
        "evaluate_sec_fetch",
        {"profile": "strict", "headers": {"Sec-Fetch-Site": "same-site", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"}},
    )
    assert strict_ss["result"]["decision"] == "deny"

    pub_img = handle_tool(
        "evaluate_sec_fetch",
        {"profile": "public_get", "method": "GET", "headers": {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Dest": "image"}},
    )
    assert pub_img["result"]["decision"] == "allow"


def test_simulate_sec_fetch_matrix() -> None:
    cases = [
        {"name": "same-origin-post", "method": "POST", "headers": {"Sec-Fetch-Site": "same-origin"}, "expect": "allow"},
        {"name": "cross-site-post", "method": "POST", "headers": {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors"}, "expect": "deny"},
        {"name": "direct-nav", "method": "GET", "headers": {"Sec-Fetch-Site": "none"}, "expect": "allow"},
    ]
    res = handle_tool("simulate_sec_fetch_matrix", {"cases": cases})["result"]
    assert res["case_count"] == 3
    assert res["mismatch_count"] == 0
    assert res["allowed_count"] == 2
    assert res["denied_count"] == 1


def test_audit_sec_fetch_vary() -> None:
    good = handle_tool("audit_sec_fetch_vary", {"vary": "Sec-Fetch-Site, Sec-Fetch-Mode, Sec-Fetch-Dest"})
    assert good["result"]["score"] == 100
    assert good["result"]["missing_tokens"] == []

    bad = handle_tool("audit_sec_fetch_vary", {"vary": "Accept-Encoding", "cache_control": "public, max-age=300"})
    assert bad["result"]["score"] < 30
    assert len(bad["result"]["missing_tokens"]) == 3


def test_generate_isolation_policy_and_summary() -> None:
    pol = handle_tool("generate_isolation_policy", {"profile": "balanced", "allow_paths": ["/webhooks"]})["result"]
    assert pol["profile"] == "balanced"
    assert len(pol["rules"]) >= 3

    summ = handle_tool("sec_fetch_summary", {"vary": "Sec-Fetch-Site, Sec-Fetch-Mode, Sec-Fetch-Dest", "cases": []})
    assert summ["ok"] is True
    assert summ["result"]["vary_audit"]["score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("evaluate_sec_fetch", {"headers": "bad"})["ok"] is False
    assert handle_tool("evaluate_sec_fetch", {"headers": {}, "profile": "invalid"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_sec_fetch_vary", "--args", json.dumps({"vary": "Sec-Fetch-Site"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "audit_sec_fetch_vary", "--args", "{bad"]) == 1
