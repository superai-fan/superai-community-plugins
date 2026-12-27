"""Unit tests for app-store-meta-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_screenshot_specs,
    audit_store_listing,
    check_release_notes_parity,
    handle_tool_call,
    optimize_ios_keywords,
)
from src.app_store_meta_qa import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-app-store-meta-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_store_listing",
        "optimize_ios_keywords",
        "audit_screenshot_specs",
        "check_release_notes_parity",
    }


def test_audit_store_listing_ios_clean_and_issues() -> None:
    good = {
        "title": "Pulse Note",
        "subtitle": "Offline field notes",
        "description": "Fast offline-first Markdown notes for remote teams.",
        "keywords": "markdown,offline,sync,journal",
        "release_notes": "Improved sync reliability.",
        "privacy_url": "https://app.example.com/privacy",
    }
    res = audit_store_listing("ios", good)
    assert res["passed"] is True
    assert res["score"] == 100

    bad = {
        "title": "A" * 40,
        "subtitle": "TODO subtitle",
        "description": "Lorem ipsum dolor sit amet",
        "keywords": "k," * 60,
        "privacy_url": "http://app.example.com/privacy",
    }
    rep = audit_store_listing("ios", bad)
    assert rep["passed"] is False
    ids = {f["rule_id"] for f in rep["findings"]}
    assert "ASM-002" in ids
    assert "ASM-006" in ids
    assert "ASM-014" in ids
    assert "ASM-015" in ids


def test_audit_store_listing_android_short_desc() -> None:
    res = audit_store_listing(
        "android",
        {
            "title": "FieldOps",
            "short_description": "X" * 95,
            "description": "Reliable mobile operations.",
            "privacy_url": "https://app.example.com/privacy",
        },
    )
    assert res["passed"] is False
    assert any(f["rule_id"] == "ASM-009" for f in res["findings"])


def test_optimize_ios_keywords_dedup_overlap_and_byte_cap() -> None:
    out = optimize_ios_keywords(
        keywords="pulse,note,markdown,offline,sync,markdown,field,journal,planner",
        title="Pulse Note",
        max_bytes=25,
    )
    assert "pulse" in out["dropped_title_overlaps"]
    assert "markdown" in out["dropped_duplicates"]
    assert out["used_bytes"] <= 25
    assert len(out["dropped_overflow"]) >= 1


def test_audit_screenshot_specs_valid_and_short() -> None:
    shots = [
        {"name": "s1.png", "width": 1170, "height": 2532},
        {"name": "s2.png", "width": 1170, "height": 2532},
        {"name": "s3.png", "width": 1170, "height": 2532},
    ]
    assert audit_screenshot_specs("ios", shots)["passed"] is True
    assert audit_screenshot_specs("ios", shots[:1])["passed"] is False


def test_check_release_notes_parity() -> None:
    ok = check_release_notes_parity(
        "android",
        {"en": "Faster sync and stability fixes.", "zh": "提升同步速度并修复稳定性问题。"},
        required_locales=["en", "zh"],
    )
    assert ok["passed"] is True

    bad = check_release_notes_parity(
        "android",
        {"en": "TODO " + "x" * 510},
        required_locales=["en", "zh"],
    )
    assert bad["passed"] is False
    ids = {f["rule_id"] for f in bad["findings"]}
    assert "ASM-RN-001" in ids
    assert "ASM-RN-003" in ids
    assert "ASM-RN-004" in ids


def test_invalid_platform_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported platform"):
        audit_store_listing("desktop", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("optimize_ios_keywords", {"keywords": "sync,notes,sync"})
    assert res["packed_keywords"] == "sync,notes"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
