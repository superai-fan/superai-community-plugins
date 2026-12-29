"""Unit tests for release-art-check."""

from __future__ import annotations

import json
import pytest

from src.release_art_check import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_sbom_licenses,
    handle_tool_call,
    main,
    parse_checksums_text,
    render_release_gate_md,
    verify_release_manifest,
)


VALID_DIGEST_A = "a" * 64
VALID_DIGEST_B = "b" * 64

CLEAN_ARTIFACTS = [
    {"name": "app-1.2.0-linux.tar.gz", "version": "1.2.0", "platform": "linux-amd64", "size_bytes": 4096, "sha256": VALID_DIGEST_A},
    {"name": "app-1.2.0-macos.tar.gz", "version": "v1.2.0", "platform": "darwin-arm64", "size_bytes": 4096, "sha256": VALID_DIGEST_B},
]


def test_verify_release_manifest_passes_clean_release():
    res = verify_release_manifest(
        "1.2.0",
        CLEAN_ARTIFACTS,
        required_platforms=["linux-amd64", "darwin-arm64"],
    )
    assert res["passed"] is True
    assert res["finding_count"] == 0


def test_verify_release_manifest_catches_all_defects():
    bad = [
        {"name": "dup.tgz", "version": "1.1.0", "platform": "linux-amd64", "size_bytes": 0, "sha256": "not-hex"},
        {"name": "dup.tgz", "version": "1.2.0", "platform": "linux-amd64", "size_bytes": 100, "sha256": ""},
    ]
    res = verify_release_manifest("1.2.0", bad, required_platforms=["linux-amd64", "windows-amd64"])
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert {
        "duplicate_filename",
        "version_mismatch",
        "empty_artifact",
        "invalid_sha256",
        "missing_checksum",
        "missing_platform",
    }.issubset(rules)


def test_parse_checksums_text_handles_valid_and_errors():
    text = f"{VALID_DIGEST_A}  app-linux.tar.gz\n{VALID_DIGEST_B} *app-macos.tar.gz\nbadline\n{VALID_DIGEST_A}  app-linux.tar.gz\n"
    parsed = parse_checksums_text(text)
    assert parsed["valid"] is False
    assert parsed["entry_count"] == 2
    assert parsed["error_count"] == 2


def test_audit_sbom_licenses_flags_missing_denied_and_unlisted():
    comps = [
        {"name": "ok-lib", "license": "MIT"},
        {"name": "bad-lib", "license": "AGPL-3.0-only"},
        {"name": "mystery", "license": ""},
        {"name": "custom", "license": "Proprietary"},
    ]
    res = audit_sbom_licenses(comps)
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert rules == {"denied_license", "missing_license", "unlisted_license"}


def test_render_release_gate_md_go_and_nogo():
    go_rep = render_release_gate_md("1.2.0", CLEAN_ARTIFACTS, components=[{"name": "core", "license": "Apache-2.0"}])
    assert go_rep["verdict"] == "GO"
    assert "**GO**" in go_rep["markdown"]
    nogo_rep = render_release_gate_md("1.2.0", [], components=[{"name": "x", "license": "AGPL-3.0-only"}])
    assert nogo_rep["verdict"] == "NO_GO"


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty"):
        verify_release_manifest("", CLEAN_ARTIFACTS)
    with pytest.raises(ValueError, match="must be a string"):
        parse_checksums_text(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("verify_release_manifest", {"expected_version": "1.2.0", "artifacts": CLEAN_ARTIFACTS})
    assert res["passed"] is True
    assert PLUGIN_ID == "superai-release-art-check"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "verify_release_manifest",
        "parse_checksums_text",
        "audit_sbom_licenses",
        "render_release_gate_md",
    }


def test_clean_checksums_text_passes():
    text = f"{VALID_DIGEST_A}  pkg-a.whl\n{VALID_DIGEST_B}  pkg-b.tar.gz\n"
    parsed = parse_checksums_text(text)
    assert parsed["valid"] is True
    assert parsed["entry_count"] == 2
