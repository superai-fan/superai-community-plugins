"""Unit tests for spec-glossary-xref plugin."""

from __future__ import annotations

import json

import pytest

from src.spec_glossary_xref import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_glossary_aliases,
    build_term_index,
    find_unlinked_mentions,
    handle_tool_call,
    inject_glossary_links,
    main,
)

GLOSSARY = [
    {"term": "SLA", "aliases": ["Service Level Agreement"], "definition": "Contractual uptime target."},
    {"term": "Circuit Breaker", "aliases": ["CB"], "definition": "Stops cascading failures."},
]

DOC = """# SLA Architecture

Our SLA covers uptime. A second SLA mention stays plain.
We use `SLA` inside inline code and [SLA](#existing) in links.

## Resilience
A Circuit Breaker protects downstream nodes. Later CB triggers fallback.

```text
Circuit Breaker inside code fence is skipped.
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-spec-glossary-xref"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_glossary_aliases",
        "inject_glossary_links",
        "build_term_index",
        "find_unlinked_mentions",
    }


def test_audit_glossary_clean() -> None:
    res = audit_glossary_aliases(GLOSSARY)
    assert res["valid"] is True
    assert res["term_count"] == 2
    assert res["error_count"] == 0


def test_audit_glossary_catches_ambiguity_and_duplicates() -> None:
    bad = [
        {"term": "Token", "aliases": ["TK"], "definition": "Auth token."},
        {"term": "Ticket", "aliases": ["TK"]},
    ]
    res = audit_glossary_aliases(bad)
    assert res["valid"] is False
    assert res["ambiguous_aliases"] == [{"alias": "tk", "terms": ["Token", "Ticket"]}]
    assert res["warning_count"] == 1


def test_inject_links_first_only_skips_protected() -> None:
    res = inject_glossary_links(DOC, GLOSSARY, first_only=True, append_glossary=True)
    assert res["link_count"] == 2
    md = res["markdown"]
    assert "# SLA Architecture" in md
    assert "Our [SLA](#glossary-sla) covers uptime. A second SLA mention stays plain." in md
    assert "`SLA`" in md
    assert "[SLA](#existing)" in md
    assert "A [Circuit Breaker](#glossary-circuit-breaker) protects" in md
    assert "Later CB triggers fallback." in md
    assert "```text\nCircuit Breaker inside code fence is skipped.\n```" in md
    assert "## Glossary" in md


def test_inject_links_all_occurrences() -> None:
    res = inject_glossary_links(DOC, GLOSSARY, first_only=False)
    assert res["link_count"] == 4


def test_find_unlinked_mentions() -> None:
    res = find_unlinked_mentions(DOC, GLOSSARY)
    assert res["mention_count"] == 4
    assert res["terms_found"] == 2


def test_build_term_index() -> None:
    idx = build_term_index(DOC, GLOSSARY)
    assert idx["indexed_term_count"] == 2
    assert "### C" in idx["index_markdown"]
    assert "### S" in idx["index_markdown"]
    assert "Resilience" in idx["index_markdown"]


def test_errors_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="missing term"):
        audit_glossary_aliases([{"definition": "No term"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    assert handle_tool_call("audit_glossary_aliases", {"glossary": GLOSSARY})["valid"] is True
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
