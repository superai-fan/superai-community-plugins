"""Unit tests for voice-glossary-ipa plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_lexicon_to_text,
    export_pls_xml,
    handle_tool_call,
    scan_script_pronunciation,
    validate_lexicon,
)

SAMPLE_LEXICON = [
    {"grapheme": "SuperAI", "phoneme": "ˈsuːpər eɪ aɪ", "alphabet": "ipa"},
    {"grapheme": "SQL", "alias": "sequel"},
    {"grapheme": "read", "phoneme": "riːd"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-voice-glossary-ipa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_lexicon",
        "scan_script_pronunciation",
        "apply_lexicon_to_text",
        "export_pls_xml",
    }


def test_validate_lexicon_valid_and_invalid() -> None:
    ok = validate_lexicon(SAMPLE_LEXICON)
    assert ok["passed"] is True
    assert ok["valid_entry_count"] == 3

    bad = [
        {"grapheme": "", "alias": "blank"},
        {"grapheme": "API", "alias": "api"},
        {"grapheme": "api", "phoneme": "<bad>"},
        {"grapheme": "EmptyHint"},
    ]
    rep = validate_lexicon(bad)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "missing_grapheme" in codes
    assert "redundant_alias" in codes
    assert "duplicate_grapheme" in codes
    assert "invalid_phoneme_chars" in codes
    assert "missing_pronunciation" in codes


def test_scan_script_detects_homographs_and_acronyms() -> None:
    script = "Please read the live SQL and JSON docs before recording the bass track."
    scan = scan_script_pronunciation(script, entries=SAMPLE_LEXICON)
    words = {h["word"] for h in scan["homographs"]}
    assert {"read", "live", "bass"}.issubset(words)
    read_entry = next(h for h in scan["homographs"] if h["word"] == "read")
    assert read_entry["covered_by_lexicon"] is True
    acronyms = {a["acronym"] for a in scan["undefined_acronyms"]}
    assert "JSON" in acronyms
    assert "SQL" not in acronyms
    assert "SQL" in scan["matched_lexicon_terms"]


def test_apply_lexicon_ssml_mode_escapes_xml() -> None:
    text = "SuperAI & SQL make audio R&D easy to read."
    res = apply_lexicon_to_text(text, SAMPLE_LEXICON, mode="ssml")
    assert res["replacements"] == 3
    assert "&amp;" in res["output"]
    assert '<phoneme alphabet="ipa" ph="ˈsuːpər eɪ aɪ">SuperAI</phoneme>' in res["output"]
    assert '<sub alias="sequel">SQL</sub>' in res["output"]
    ET.fromstring(res["output"])


def test_apply_lexicon_alias_and_annotated_modes() -> None:
    text = "Use SQL with SuperAI."
    alias_out = apply_lexicon_to_text(text, SAMPLE_LEXICON, mode="alias")
    assert "sequel" in alias_out["output"]

    ann_out = apply_lexicon_to_text(text, SAMPLE_LEXICON, mode="annotated")
    assert "SuperAI [/ˈsuːpər eɪ aɪ/]" in ann_out["output"]
    assert "SQL [sequel]" in ann_out["output"]


def test_export_pls_xml_well_formed() -> None:
    res = export_pls_xml(SAMPLE_LEXICON, lang="en-US", alphabet="ipa")
    assert res["entry_count"] == 3
    assert "pronunciation-lexicon" in res["xml"]
    root = ET.fromstring(res["xml"])
    assert len(list(root)) == 3


def test_export_pls_rejects_invalid_lexicon() -> None:
    with pytest.raises(ValueError, match="failed validation"):
        export_pls_xml([{"grapheme": "NoHint"}])


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("validate_lexicon", {"entries": SAMPLE_LEXICON})
    assert res["passed"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported mode"):
        apply_lexicon_to_text("Hello", SAMPLE_LEXICON, mode="html")
    with pytest.raises(ValueError, match="non-empty"):
        scan_script_pronunciation("   ")
