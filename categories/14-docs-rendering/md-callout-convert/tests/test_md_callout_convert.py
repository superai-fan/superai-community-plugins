"""Unit tests for md-callout-convert plugin."""

from __future__ import annotations

import json

import pytest

from src.md_callout_convert import (
    PLUGIN_ID,
    TOOL_SPEC,
    convert_callouts,
    detect_callouts,
    handle_tool_call,
    main,
    normalize_callout_kinds,
    summarize_callout_dialects,
)

MIXED_DOC = """# Guide

> [!NOTE]
> GitHub note body.

> [!danger]- Secret Details
> Hidden obsidian text.

!!! hint "Pro Tip"
    Use cached builds.

:::warning[Rate Limit]
Back off after 429.
:::

```markdown
> [!NOTE]
> Ignore fenced code block!
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-callout-convert"
    assert {t["name"] for t in TOOL_SPEC} == {
        "detect_callouts",
        "convert_callouts",
        "normalize_callout_kinds",
        "summarize_callout_dialects",
    }


def test_detect_callouts_skips_code_fence() -> None:
    res = detect_callouts(MIXED_DOC)
    assert res["callout_count"] == 4
    dialects = [c["dialect"] for c in res["callouts"]]
    assert dialects == ["github", "obsidian", "mkdocs", "docusaurus"]
    assert res["callouts"][1]["kind"] == "caution"
    assert res["callouts"][1]["fold"] == "collapsed"


def test_convert_to_github_alerts() -> None:
    res = convert_callouts(MIXED_DOC, target_dialect="github")
    assert res["converted_count"] == 4
    assert "> [!CAUTION]" in res["markdown"]
    assert "> **Secret Details**" in res["markdown"]
    assert "> [!TIP]" in res["markdown"]
    assert "```markdown\n> [!NOTE]\n> Ignore fenced code block!\n```" in res["markdown"]


def test_convert_to_docusaurus_and_html_roundtrip() -> None:
    src = '> [!tip]+ Fast Path\n> Use <batch> mode.\n'
    docu = convert_callouts(src, target_dialect="docusaurus")
    assert ":::tip[Fast Path]" in docu["markdown"]
    as_html = convert_callouts(docu["markdown"], target_dialect="html")
    assert '<aside class="callout callout-tip" data-title="Fast Path">' in as_html["markdown"]
    assert "&lt;batch&gt;" in as_html["markdown"]
    back = detect_callouts(as_html["markdown"])
    assert back["callout_count"] == 1
    assert back["callouts"][0]["dialect"] == "html"


def test_convert_to_mkdocs_with_default_fold() -> None:
    src = "> [!NOTE]\n> Line one.\n"
    res = convert_callouts(src, target_dialect="mkdocs", default_fold="collapsed")
    assert "??? note\n    Line one." in res["markdown"]


def test_normalize_callout_kinds() -> None:
    src = '!!! danger "Oops"\n    Boom.\n\n> [!hint] Easy\n> Try again.\n'
    res = normalize_callout_kinds(src)
    assert res["normalized_count"] == 2
    assert '!!! caution "Oops"' in res["markdown"]
    assert "> [!tip] Easy" in res["markdown"]


def test_summarize_callout_dialects() -> None:
    res = summarize_callout_dialects(MIXED_DOC)
    assert res["callout_count"] == 4
    assert res["foldable_count"] == 1
    assert res["titled_count"] == 3
    assert any("Mixed callout dialects" in w for w in res["warnings"])


def test_errors_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unsupported target_dialect"):
        convert_callouts(MIXED_DOC, target_dialect="rst")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert handle_tool_call("detect_callouts", {"markdown": MIXED_DOC})["callout_count"] == 4
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
