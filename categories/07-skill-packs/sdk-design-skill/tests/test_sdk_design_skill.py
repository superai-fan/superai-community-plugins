"""Tests for sdk-design-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-sdk-design-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: sdk-design-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_sdk_surface() -> None:
    good = handle_tool("audit_sdk_surface", {
        "consistent_naming": True,
        "typed_error_hierarchy": True,
        "surfaces_request_id": True,
        "max_positional_params": 2,
        "leaks_raw_transport_errors": False,
        "strict_types_shipped": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_sdk_surface", {"typed_error_hierarchy": False, "leaks_raw_transport_errors": True})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_audit_sdk_resilience() -> None:
    good = handle_tool("audit_sdk_resilience", {
        "default_timeout_sec": 30,
        "exponential_backoff_jitter": True,
        "supports_cancellation": True,
        "supports_idempotency_key": True,
        "max_retries": 3,
        "retryable_statuses": [429, 502, 503],
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_sdk_resilience", {
        "default_timeout_sec": 0,
        "exponential_backoff_jitter": False,
        "max_retries": 3,
        "retryable_statuses": [400, 503],
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_pagination_and_semver() -> None:
    good = handle_tool("audit_pagination_and_semver", {
        "auto_paginator": True,
        "opaque_cursors": True,
        "semver_committed": True,
        "deprecation_warnings": True,
        "changelog_maintained": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_pagination_and_semver", {"semver_committed": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_sdk_dx_quickstart() -> None:
    full = handle_tool("audit_sdk_dx_quickstart", {
        "quickstart_under_5min": True,
        "runnable_examples": True,
        "api_reference_complete": True,
        "troubleshooting_guide": True,
    })
    assert full["ok"] is True and full["result"]["dx_score"] == 100

    empty = handle_tool("audit_sdk_dx_quickstart", {})
    assert empty["ok"] is True and empty["result"]["status"] == "BLOCKED"


def test_render_sdk_review() -> None:
    rep = handle_tool("render_sdk_review", {
        "sdk_name": "superai-py",
        "surface": {"consistent_naming": True, "typed_error_hierarchy": True, "surfaces_request_id": True, "strict_types_shipped": True},
        "resilience": {"default_timeout_sec": 20, "exponential_backoff_jitter": True, "supports_cancellation": True, "supports_idempotency_key": True, "max_retries": 2},
        "pagination_semver": {"auto_paginator": True, "opaque_cursors": True, "semver_committed": True, "deprecation_warnings": True, "changelog_maintained": True},
        "dx": {"quickstart_under_5min": True, "runnable_examples": True, "api_reference_complete": True, "troubleshooting_guide": True},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("render_sdk_review", {})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_sdk_dx_quickstart", "--args", json.dumps({"quickstart_under_5min": True, "runnable_examples": True})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["dx_score"] == 50
    assert main(["--tool", "audit_sdk_dx_quickstart", "--args", "{bad"]) == 2
