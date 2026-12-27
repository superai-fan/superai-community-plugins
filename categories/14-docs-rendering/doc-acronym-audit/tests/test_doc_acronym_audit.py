"""Unit tests for doc-acronym-audit plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_acronym_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_acronym_definitions,
    build_acronym_glossary,
    extract_acronyms,
    handle_tool_call,
    main,
    suggest_first_expansions,
)

SAMPLE_DOC = """# Recovery Plan

Our RTO target is strict.
We define Service Level Agreement (SLA) for uptime.
Later we mention Recovery Time Objective (RTO) here.
Another note mentions API and JSON.
Conflict line: Service Level Assurance (SLA).
Undefined term: MTTR stays open.

```text
FAKEACR inside code block must be ignored.
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-acronym-audit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_acronyms",
        "audit_acronym_definitions",
        "build_acronym_glossary",
        "suggest_first_expansions",
    }


def test_extract_acronyms_skips_code_fence() -> None:
    res = extract_acronyms(SAMPLE_DOC)
    names = {a["acronym"] for a in res["acronyms"]}
    assert {"RTO", "SLA", "API", "JSON", "MTTR"}.issubset(names)
    assert "FAKEACR" not in names


def test_audit_flags_undefined_late_and_inconsistent() -> None:
    res = audit_acronym_definitions(SAMPLE_DOC)
    assert res["valid"] is False
    assert "MTTR" in res["undefined_acronyms"]
    assert "RTO" in res["late_defined_acronyms"]
    assert "SLA" in res["inconsistent_acronyms"]
    assert "API" not in res["undefined_acronyms"]


def test_audit_respects_custom_allowlist_and_known_defs() -> None:
    doc = "We track MTTR and SLO daily."
    res = audit_acronym_definitions(
        doc,
        allowlist=["SLO"],
        known_definitions={"MTTR": "Mean Time To Recovery"},
    )
    assert res["valid"] is True
    assert res["undefined_acronyms"] == []


def test_build_acronym_glossary() -> None:
    out = build_acronym_glossary(SAMPLE_DOC, known_definitions={"MTTR": "Mean Time To Recovery"})
    assert out["entry_count"] >= 4
    assert "| **MTTR** | Mean Time To Recovery |" in out["markdown"]
    assert "| **SLA** | Service Level Agreement |" in out["markdown"]


def test_suggest_first_expansions() -> None:
    res = suggest_first_expansions("Track MTTR and API.", {"MTTR": "Mean Time To Recovery"})
    assert res["suggestion_count"] == 1
    assert res["suggestions"][0]["suggested"] == "Mean Time To Recovery (MTTR)"


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="min_length"):
        extract_acronyms("API", min_length=1)
    with pytest.raises(ValueError, match="must be a string"):
        extract_acronyms(123)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_acronyms", {"markdown": "Using SLO metrics."})
    assert res["acronym_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
