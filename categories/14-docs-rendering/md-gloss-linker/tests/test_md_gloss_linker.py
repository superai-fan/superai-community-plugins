"""Unit tests for md-gloss-linker plugin."""

from __future__ import annotations

import json

import pytest

from src.md_gloss_linker import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_abbreviations,
    extract_abbreviations,
    handle_tool_call,
    inject_abbreviation_defs,
    main,
    render_abbr_html,
)

DOC = """# Spec

Our SLA covers API uptime and SLA credits.
Skip `SLA` inside inline code.

```text
Skip RTO inside code fence.
```

*[SLA]: Service Level Agreement
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-gloss-linker"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_abbreviations",
        "inject_abbreviation_defs",
        "render_abbr_html",
        "audit_abbreviations",
    }


def test_extract_abbreviations() -> None:
    res = extract_abbreviations(DOC)
    assert res["definition_count"] == 1
    assert res["definitions"]["SLA"] == "Service Level Agreement"


def test_inject_abbreviation_defs_only_used() -> None:
    res = inject_abbreviation_defs(
        DOC,
        {"API": "Application Programming Interface", "RTO": "Recovery Time Objective"},
        only_used=True,
    )
    assert res["added_count"] == 1
    assert "*[API]: Application Programming Interface" in res["markdown"]
    assert "*[RTO]:" not in res["markdown"]


def test_render_abbr_html_first_only_skips_code() -> None:
    out = render_abbr_html(DOC, first_only=True)
    assert out["annotated_count"] == 1
    assert '<abbr title="Service Level Agreement">SLA</abbr> covers API uptime and SLA credits.' in out["html"]
    assert "`SLA`" in out["html"]


def test_audit_abbreviations_flags_issues() -> None:
    md = "Use SLA and API.\n\n*[SLA]: A\n*[SLA]: B\n*[OLD]: Legacy\n"
    res = audit_abbreviations(md)
    assert res["valid"] is False
    assert res["undefined_acronyms"] == ["API"]
    assert res["unused_definitions"] == ["OLD"]
    assert res["duplicate_definitions"] == ["SLA"]


def test_audit_respects_allowlist() -> None:
    res = audit_abbreviations(DOC, allowlist=["API"])
    assert res["valid"] is True
    assert res["undefined_acronyms"] == []


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        extract_abbreviations(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must be a dict"):
        inject_abbreviation_defs(DOC, "bad")  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_abbreviations", {"markdown": DOC})
    assert res["definition_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
