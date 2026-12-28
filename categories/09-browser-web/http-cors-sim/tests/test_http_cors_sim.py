"""Tests for superai-http-cors-sim."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-http-cors-sim"
    assert manifest["slug"] == "http-cors-sim"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_classify_same_origin_simple_and_preflight() -> None:
    same = handle_tool(
        "classify_cors_request",
        {"request": {"origin": "https://app.example.com", "target": "https://app.example.com/api", "method": "DELETE"}},
    )
    assert same["ok"] is True
    assert same["result"]["kind"] == "same-origin"

    simple = handle_tool(
        "classify_cors_request",
        {"request": {"origin": "https://app.example.com", "target": "https://api.example.com/items", "method": "GET"}},
    )
    assert simple["ok"] is True
    assert simple["result"]["kind"] == "simple"

    pre = handle_tool(
        "classify_cors_request",
        {
            "request": {
                "origin": "https://app.example.com",
                "target": "https://api.example.com/items",
                "method": "POST",
                "headers": {"Content-Type": "application/json", "X-Trace": "1"},
            }
        },
    )
    assert pre["ok"] is True
    assert pre["result"]["requires_preflight"] is True
    assert set(pre["result"]["non_simple_headers"]) == {"content-type", "x-trace"}


def test_simulate_preflight_allow_and_block() -> None:
    policy = {
        "allow_origin": "https://app.example.com",
        "allow_methods": ["GET", "POST", "PATCH"],
        "allow_headers": ["Content-Type"],
        "allow_credentials": True,
        "max_age": 600,
    }
    ok_req = {
        "origin": "https://app.example.com",
        "target": "https://api.example.com/items",
        "method": "PATCH",
        "headers": {"Content-Type": "application/json"},
        "credentials": True,
    }
    assert handle_tool("simulate_preflight", {"request": ok_req, "policy": policy})["result"]["allowed"] is True

    bad_req = {
        "origin": "https://other.example.org",
        "target": "https://api.example.com/items",
        "method": "DELETE",
        "headers": {"X-Custom": "1"},
    }
    bad = handle_tool("simulate_preflight", {"request": bad_req, "policy": policy})["result"]
    assert bad["allowed"] is False
    assert len(bad["errors"]) == 3


def test_simulate_cors_request_expose_headers() -> None:
    policy = {
        "allow_origin": "https://app.example.com",
        "allow_credentials": True,
        "expose_headers": ["X-Request-Id"],
    }
    req = {
        "origin": "https://app.example.com",
        "target": "https://api.example.com/data",
        "method": "GET",
        "credentials": True,
        "read_response_headers": ["Content-Type", "X-Request-Id", "X-Internal"],
    }
    res = handle_tool("simulate_cors_request", {"request": req, "policy": policy})["result"]
    assert res["allowed"] is True
    assert res["readable_headers"] == ["content-type", "x-request-id"]
    assert res["blocked_response_headers"] == ["x-internal"]


def test_audit_cors_policy_detects_misconfigs() -> None:
    bad_policy = {
        "allow_origin": "*",
        "allow_credentials": True,
        "allow_methods": ["*", "DELETE"],
        "allow_headers": "*",
        "max_age": 200000,
    }
    res = handle_tool("audit_cors_policy", {"policy": bad_policy})["result"]
    codes = {f["code"] for f in res["findings"]}
    assert "wildcard_origin_with_credentials" in codes
    assert "wildcard_allow_methods" in codes
    assert "wildcard_allow_headers" in codes
    assert "destructive_method_on_wildcard" in codes
    assert "excessive_preflight_max_age" in codes
    assert res["score"] < 30

    missing_vary = handle_tool("audit_cors_policy", {"policy": {"allow_origin": "https://app.example.com"}})["result"]
    assert any(f["code"] == "missing_vary_origin" for f in missing_vary["findings"])


def test_cors_matrix_test() -> None:
    policy = {"allow_origin": "https://app.example.com", "allow_methods": ["GET", "POST"]}
    cases = [
        {"name": "ok-get", "origin": "https://app.example.com", "target": "https://api.example.com/a", "method": "GET", "expect_allowed": True},
        {"name": "bad-origin", "origin": "https://evil.example.org", "target": "https://api.example.com/a", "method": "GET", "expect_allowed": False},
        {"name": "bad-method", "origin": "https://app.example.com", "target": "https://api.example.com/a", "method": "DELETE", "expect_allowed": False},
    ]
    res = handle_tool("cors_matrix_test", {"cases": cases, "policy": policy})["result"]
    assert res["case_count"] == 3
    assert res["allowed_count"] == 1
    assert res["blocked_count"] == 2
    assert res["mismatch_count"] == 0


def test_wildcard_credentials_rejection() -> None:
    res = handle_tool(
        "simulate_cors_request",
        {
            "request": {"origin": "https://app.example.com", "target": "https://api.example.com/a", "method": "GET", "credentials": True},
            "policy": {"allow_origin": "*", "allow_credentials": True},
        },
    )["result"]
    assert res["allowed"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("classify_cors_request", {"request": {"origin": "bad", "target": "https://api.example.com"}})["ok"] is False
    assert handle_tool("audit_cors_policy", {"policy": "nope"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_cors_policy", "--args", json.dumps({"policy": {"allow_origin": "https://app.example.com", "vary": "Origin"}})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "audit_cors_policy", "--args", "bad-json"]) == 1
