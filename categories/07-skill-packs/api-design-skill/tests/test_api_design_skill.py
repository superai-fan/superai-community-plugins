"""Tests for api-design-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import api_design_skill as mod

EXPECTED_MANIFEST_KEYS = {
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


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-api-design-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: api-design-skill" in skill
    assert "OpenAPI 3.1" in skill


def test_lint_paths_clean_rest_surface() -> None:
    res = mod.lint_paths([
        "GET /v1/users -> List users",
        "POST /v1/users -> Create user",
        "GET /v1/users/{user_id}/orders -> List orders",
        "POST /v1/orders/{order_id}:cancel -> Cancel order",
    ])
    assert res["error_count"] == 0
    assert res["warning_count"] == 0
    assert res["naming_score"] == 100
    assert res["versions_detected"] == ["/v1"]


def test_lint_paths_flags_verbs_singular_casing_depth_and_slash() -> None:
    res = mod.lint_paths([
        "POST /getUsers/",
        "GET /v1/user_profile",
        "GET /v2/shippingAddresses",
        "GET /v1/orgs/{o}/teams/{t}/projects/{p}/tasks",
    ], max_depth=4)
    rules = {item["rule"] for item in res["issues"]}
    assert "verb_leak" in rules
    assert "trailing_slash" in rules
    assert "missing_version_prefix" in rules
    assert "mixed_casing" in rules
    assert "inconsistent_versions" in rules
    assert "excessive_nesting" in rules
    assert "singular_resource" in rules


def test_validate_conventions_pagination_and_error_envelope() -> None:
    res = mod.validate_conventions(
        endpoints=[
            {"method": "GET", "path": "/v1/orders", "status_codes": [200], "query_params": ["cursor", "limit"]},
            {"method": "GET", "path": "/v1/items", "status_codes": [200], "query_params": ["page", "page_size"]},
            {"method": "DELETE", "path": "/v1/orders/{id}", "status_codes": [201], "returns_error_in_200": True},
        ],
        error_envelope={"type": "https://example.com/errors/not-found", "title": "Not Found", "status": 404},
    )
    rules = {item["rule"] for item in res["issues"]}
    assert "mixed_pagination_styles" in rules
    assert "error_in_200_ok" in rules
    assert "unexpected_success_status" in rules
    assert res["error_envelope"]["style"] == "rfc9457_problem_details"


def test_score_maturity_levels() -> None:
    l2 = mod.score_maturity(
        ["GET /v1/users", "POST /v1/users", "DELETE /v1/users/{id}"],
        error_envelope={"type": "https://example.com/err", "title": "Err", "status": 400},
    )
    assert l2["richardson_level"] == 2
    assert l2["grade"] == "A"

    l3 = mod.score_maturity(
        [{"method": "GET", "path": "/v1/users", "has_links": True}, "POST /v1/users"],
        error_envelope={"error": {"code": "BAD_INPUT", "message": "Invalid"}},
    )
    assert l3["richardson_level"] == 3


def test_generate_openapi_31_skeleton() -> None:
    res = mod.generate_openapi(
        routes=[
            "GET /v1/invoices -> List invoices",
            "POST /v1/invoices -> Create invoice",
            "DELETE /v1/invoices/{invoice_id} -> Delete invoice",
        ],
        title="Billing API",
        version="2.0.0",
        server_url="https://api.example.com",
        error_style="problem_details",
        pagination="cursor",
    )
    spec = res["openapi"]
    assert spec["openapi"] == "3.1.0"
    assert spec["info"]["title"] == "Billing API"
    assert res["operation_count"] == 3
    assert "requestBody" in spec["paths"]["/v1/invoices"]["post"]
    assert "201" in spec["paths"]["/v1/invoices"]["post"]["responses"]
    assert "204" in spec["paths"]["/v1/invoices/{invoice_id}"]["delete"]["responses"]
    param_names = [p["name"] for p in spec["paths"]["/v1/invoices"]["get"]["parameters"]]
    assert "cursor" in param_names and "limit" in param_names


def test_review_api_spec_envelope_and_markdown() -> None:
    out = mod.handle_tool(
        "review_api_spec",
        {
            "title": "Orders Design Review",
            "routes": ["GET /v1/orders", "POST /v1/orders"],
            "error_envelope": {"code": "ERR", "message": "msg", "request_id": "abc"},
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "review_api_spec"
    assert "# Orders Design Review" in out["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("lint_paths", {"routes": []})["ok"] is False
    assert mod.handle_tool("generate_openapi", {"routes": ["GET /v1/a"], "pagination": "invalid"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_maturity", "--args", json.dumps({"routes": ["GET /v1/books", "POST /v1/books"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["richardson_level"] == 2
