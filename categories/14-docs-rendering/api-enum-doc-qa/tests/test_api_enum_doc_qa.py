"""Unit tests for api-enum-doc-qa plugin."""

from __future__ import annotations

import json

import pytest

from src.api_enum_doc_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_enum_quality,
    diff_enum_versions,
    extract_enums,
    handle_tool_call,
    main,
    render_enum_docs_markdown,
)

V1 = {
    "components": {
        "schemas": {
            "OrderStatus": {
                "type": "string",
                "enum": ["pending", "paid", "SHIPPED", "Paid"],
                "x-enum-descriptions": {"pending": "Awaiting payment"},
            },
            "Role": {
                "type": "string",
                "enum": ["admin", "member"],
                "x-enum-descriptions": {"admin": "Full access", "member": "Standard access"},
            },
        }
    }
}

V2 = {
    "components": {
        "schemas": {
            "OrderStatus": {
                "type": "string",
                "enum": ["pending", "paid", "refunded"],
            },
            "Role": {
                "type": "string",
                "enum": ["admin", "member"],
                "x-enum-descriptions": {"admin": "Full access", "member": "Standard access"},
            },
        }
    }
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-api-enum-doc-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_enums",
        "audit_enum_quality",
        "diff_enum_versions",
        "render_enum_docs_markdown",
    }


def test_extract_enums() -> None:
    res = extract_enums(V1)
    assert res["enum_count"] == 2


def test_audit_enum_quality_flags_issues() -> None:
    res = audit_enum_quality(V1)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"case_collision", "mixed_case_style", "undocumented_value"}.issubset(codes)


def test_audit_clean_enum() -> None:
    clean = {
        "type": "string",
        "enum": ["open", "closed"],
        "x-enum-descriptions": {"open": "Open ticket", "closed": "Resolved ticket"},
    }
    res = audit_enum_quality(clean)
    assert res["valid"] is True
    assert res["doc_coverage_pct"] == 100.0
    assert res["warning_count"] == 0


def test_diff_enum_versions() -> None:
    diff = diff_enum_versions(V1, V2)
    assert diff["change_count"] == 1
    ch = diff["changes"][0]
    assert ch["added"] == ["refunded"]
    assert ch["removed"] == ["Paid", "SHIPPED"]
    assert diff["breaking_count"] == 2


def test_render_enum_docs_markdown() -> None:
    rep = render_enum_docs_markdown(V1, title="Enums")
    assert "# Enums" in rep["markdown"]
    assert "`pending` | Awaiting payment" in rep["markdown"]
    assert "_TBD_" in rep["markdown"]


def test_invalid_input_raises() -> None:
    with pytest.raises(ValueError, match="must be a dict"):
        extract_enums("bad")  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_enums", {"spec": V1})
    assert res["enum_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
