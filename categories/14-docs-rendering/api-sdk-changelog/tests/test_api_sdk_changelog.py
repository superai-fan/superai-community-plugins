"""Unit tests for api-sdk-changelog plugin."""

from __future__ import annotations

import json

import pytest

from src.api_sdk_changelog import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_sdk_parity,
    detect_version_drift,
    extract_deprecations,
    handle_tool_call,
    main,
    render_parity_report,
)

SDKS = {
    "python": {
        "version": "2.3.1",
        "release_date": "2026-12-20",
        "features": ["chat.create", "files.upload", "batch.submit"],
        "deprecated": [{"feature": "files.upload", "sunset": "2027-06-01", "replacement": "files.stream"}],
    },
    "typescript": {
        "version": "2.2.0",
        "release_date": "2026-12-10",
        "features": ["chat.create", "files.upload"],
        "deprecated": [],
    },
    "go": {
        "version": "1.9.4",
        "release_date": "2026-11-15",
        "features": ["chat.create"],
        "deprecated": ["files.upload"],
    },
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-api-sdk-changelog"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_sdk_parity",
        "detect_version_drift",
        "extract_deprecations",
        "render_parity_report",
    }


def test_audit_sdk_parity_detects_gaps() -> None:
    res = audit_sdk_parity(SDKS)
    assert res["sdk_count"] == 3
    assert res["baseline_count"] == 3
    assert res["fully_aligned"] is False
    assert res["gap_count"] == 3
    assert res["per_sdk"]["python"]["coverage"] == 1.0
    assert res["per_sdk"]["go"]["missing"] == ["batch.submit", "files.upload"]


def test_audit_sdk_parity_custom_baseline() -> None:
    res = audit_sdk_parity(SDKS, baseline_features=["chat.create"])
    assert res["fully_aligned"] is True
    assert res["per_sdk"]["python"]["extra"] == ["batch.submit", "files.upload"]


def test_detect_version_drift_levels() -> None:
    res = detect_version_drift(SDKS)
    assert res["leading_version"] == "2.3.1"
    assert res["drifted_count"] == 2
    by_lang = {d["sdk"]: d for d in res["sdks"]}
    assert by_lang["python"]["severity"] == "aligned"
    assert by_lang["typescript"]["severity"] == "minor_drift"
    assert by_lang["go"]["severity"] == "major_drift"


def test_detect_version_drift_handles_invalid_semver() -> None:
    res = detect_version_drift({"py": {"version": "1.0.0"}, "js": {"version": "latest"}})
    assert res["invalid_semver_sdks"] == ["js"]
    assert res["aligned"] is False


def test_extract_deprecations_inconsistency() -> None:
    res = extract_deprecations(SDKS)
    assert res["deprecation_count"] == 1
    assert res["inconsistent_features"] == ["files.upload"]
    assert res["deprecations"][0]["missing_notice_in"] == ["typescript"]


def test_render_parity_report_markdown() -> None:
    out = render_parity_report(SDKS, title="Q4 SDK Parity")
    assert "# Q4 SDK Parity" in out["markdown"]
    assert "`batch.submit`" in out["markdown"]
    assert "unmarked in: typescript" in out["markdown"]
    assert out["fully_aligned"] is False


def test_errors_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="non-empty dict"):
        audit_sdk_parity({})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bogus", {})
    assert handle_tool_call("detect_version_drift", {"sdks": SDKS})["leading_version"] == "2.3.1"
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
