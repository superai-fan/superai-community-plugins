"""Unit tests for api-mock-sandbox."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import api_mock_sandbox as mod  # noqa: E402


ROUTES = [
    {
        "method": "GET",
        "path": "/users/me",
        "status": 200,
        "delay_ms": 10,
        "body": {"id": "current-user", "role": "admin"},
    },
    {
        "method": "GET",
        "path": "/users/{user_id}/orders/:order_id",
        "status": 200,
        "latency_ms": [20, 40],
        "body": {
            "user": "{{path.user_id}}",
            "order": "{{path.order_id}}",
            "verbose": "{{query.verbose}}",
            "trace": "{{header.x-trace-id}}",
        },
        "rules": [
            {
                "name": "force-error",
                "when": {"header": {"x-mock-fail": "1"}},
                "status": 502,
                "delay_ms": 5,
                "body": {"error": "upstream unavailable"},
            }
        ],
    },
    {
        "method": "POST",
        "path": "/items",
        "status": 201,
        "body": {"created": True, "name": "{{body.name}}"},
    },
    {
        "method": "GET",
        "path": "/files/*",
        "status": 200,
        "body": {"asset": "{{path.wildcard}}"},
    },
]


def test_exact_route_beats_param_route_and_extracts_params() -> None:
    me_resp = mod.handle_tool("match_mock_route", {"routes": ROUTES, "request": {"method": "GET", "path": "/users/me"}})
    assert me_resp["ok"] is True
    assert me_resp["result"]["response"]["body"]["id"] == "current-user"

    ord_resp = mod.handle_tool(
        "match_mock_route",
        {
            "routes": ROUTES,
            "request": {
                "method": "GET",
                "path": "/users/u7/orders/o9?verbose=true",
                "headers": {"X-Trace-Id": "tr-123"},
            },
            "seed": 7,
        },
    )
    assert ord_resp["ok"] is True
    data = ord_resp["result"]
    assert data["path_params"] == {"user_id": "u7", "order_id": "o9"}
    assert data["response"]["body"] == {"user": "u7", "order": "o9", "verbose": "true", "trace": "tr-123"}
    assert 20 <= data["response"]["simulated_latency_ms"] <= 40


def test_conditional_rule_overrides_status_and_latency() -> None:
    resp = mod.handle_tool(
        "match_mock_route",
        {
            "routes": ROUTES,
            "request": {
                "method": "GET",
                "path": "/users/u1/orders/o2",
                "headers": {"x-mock-fail": "1"},
            },
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["rule_applied"] == "force-error"
    assert resp["result"]["response"]["status"] == 502
    assert resp["result"]["response"]["simulated_latency_ms"] == 5


def test_wildcard_post_body_template_and_404() -> None:
    w_resp = mod.handle_tool("match_mock_route", {"routes": ROUTES, "request": {"method": "GET", "path": "/files/js/app.js"}})
    assert w_resp["result"]["response"]["body"]["asset"] == "js/app.js"

    p_resp = mod.handle_tool(
        "match_mock_route",
        {"routes": ROUTES, "request": {"method": "POST", "path": "/items", "body": {"name": "widget"}}},
    )
    assert p_resp["result"]["response"]["status"] == 201
    assert p_resp["result"]["response"]["body"]["name"] == "widget"

    miss = mod.handle_tool("match_mock_route", {"routes": ROUTES, "request": {"method": "DELETE", "path": "/nope"}})
    assert miss["result"]["matched"] is False
    assert miss["result"]["response"]["status"] == 404


def test_simulate_mock_scenario_and_failure_rate() -> None:
    flaky = [{"method": "GET", "path": "/ping", "status": 200, "delay_ms": 15, "failure_rate": 1.0, "failure_status": 503}]
    resp = mod.handle_tool(
        "simulate_mock_scenario",
        {
            "routes": ROUTES + flaky,
            "requests": [
                {"method": "GET", "path": "/users/me"},
                {"method": "GET", "path": "/ping"},
                {"method": "GET", "path": "/missing"},
            ],
            "seed": 123,
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_requests"] == 3
    assert res["matched_count"] == 2
    assert res["unmatched_count"] == 1
    assert res["status_counts"] == {"200": 1, "503": 1, "404": 1}
    assert res["total_simulated_latency_ms"] == 25


def test_validate_mock_routes() -> None:
    good = mod.handle_tool("validate_mock_routes", {"routes": ROUTES})
    assert good["ok"] is True
    assert good["result"]["valid"] is True

    bad = mod.handle_tool(
        "validate_mock_routes",
        {
            "routes": [
                {"method": "NOPE", "path": "missing-slash", "status": 999},
                {"method": "GET", "path": "/dup", "status": 200},
                {"method": "GET", "path": "/dup", "status": 200},
            ]
        },
    )
    assert bad["ok"] is True
    assert bad["result"]["valid"] is False
    assert bad["result"]["issue_count"] == 4


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("match_mock_route", {"routes": []})["ok"] is False
    assert mod.handle_tool("simulate_mock_scenario", {"routes": [], "requests": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    payload = json.dumps({"routes": ROUTES, "request": {"method": "GET", "path": "/users/me"}})
    assert mod.main(["--tool", "match_mock_route", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["response"]["status"] == 200


def test_manifest_schema_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "api-mock-sandbox"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
