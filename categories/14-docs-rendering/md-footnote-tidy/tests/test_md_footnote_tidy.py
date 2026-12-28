"""Unit tests for md-footnote-tidy plugin."""

from __future__ import annotations

import json

import pytest

from src.md_footnote_tidy import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_footnotes,
    build_bibliography,
    convert_inline_to_ref_links,
    handle_tool_call,
    main,
    renumber_footnotes,
)

SAMPLE_MD = """First note[^beta] and second[^alpha], repeating[^beta].

```md
Ignored [^fake] inside code.
```

[^alpha]: Alpha note.
[^beta]: Beta note.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-md-footnote-tidy"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_footnotes",
        "renumber_footnotes",
        "convert_inline_to_ref_links",
        "build_bibliography",
    }


def test_audit_footnotes_clean() -> None:
    res = audit_footnotes(SAMPLE_MD)
    assert res["valid"] is True
    assert res["reference_count"] == 3
    assert res["unique_references"] == 2
    assert res["undefined_refs"] == []


def test_audit_footnotes_issues() -> None:
    bad = "Ref[^missing].\n[^orphan]: Unused.\n[^dup]: One.\n[^dup]: Two."
    res = audit_footnotes(bad)
    assert res["valid"] is False
    assert res["undefined_refs"] == ["missing"]
    assert "orphan" in res["orphan_defs"]
    assert res["duplicate_defs"] == ["dup"]


def test_renumber_footnotes_order_and_drop_orphans() -> None:
    md = SAMPLE_MD + "\n[^unused]: Extra.\n"
    res = renumber_footnotes(md, keep_orphans=False)
    assert res["mapping"] == {"beta": "1", "alpha": "2"}
    assert "First note[^1] and second[^2], repeating[^1]." in res["markdown"]
    assert "[^1]: Beta note." in res["markdown"]
    assert res["dropped_orphans"] == ["unused"]


def test_convert_inline_to_ref_links_deduplicates() -> None:
    md = "Read [Docs](https://api.example.com/docs), [Again](https://api.example.com/docs), [Home](#top)."
    res = convert_inline_to_ref_links(md, section_title="Links")
    assert res["converted_count"] == 2
    assert res["unique_urls"] == 1
    assert "[Docs][1], [Again][1], [Home](#top)." in res["markdown"]
    assert "[1]: https://api.example.com/docs" in res["markdown"]


def test_build_bibliography_styles() -> None:
    cits = [{"author": "Ada Lovelace", "year": 1843, "title": "Sketch", "venue": "Memoirs", "url": "https://api.example.com/paper"}]
    ieee = build_bibliography(cits, style="ieee")
    assert '[1] Ada Lovelace, "Sketch,"' in ieee["markdown"]
    apa = build_bibliography(cits, style="apa")
    assert "Ada Lovelace (1843)." in apa["markdown"]
    simple = build_bibliography(cits, style="simple")
    assert "**Sketch**" in simple["markdown"]


def test_build_bibliography_invalid_style_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported bibliography style"):
        build_bibliography([{"title": "X"}], style="mla")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("audit_footnotes", {"markdown": SAMPLE_MD})
    assert out["valid"] is True
