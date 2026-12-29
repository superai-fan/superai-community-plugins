"""Pronunciation Lexicon & Phoneme Hint Manager using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any
from xml.sax.saxutils import escape, quoteattr

PLUGIN_ID = "superai-voice-glossary-ipa"

PLS_NS = "http://www.w3.org/2005/01/pronunciation-lexicon"

HOMOGRAPHS: dict[str, list[str]] = {
    "read": ["riːd (present)", "rɛd (past)"],
    "lead": ["liːd (verb/guide)", "lɛd (metal)"],
    "live": ["lɪv (verb)", "laɪv (adjective/broadcast)"],
    "tear": ["tɪər (eye drop)", "tɛər (rip)"],
    "wind": ["wɪnd (breeze)", "waɪnd (coil/turn)"],
    "bow": ["baʊ (bend/front)", "boʊ (ribbon/weapon)"],
    "close": ["kloʊz (verb)", "kloʊs (near)"],
    "record": ["ˈrɛkərd (noun)", "rɪˈkɔːrd (verb)"],
    "present": ["ˈprɛzənt (noun/adj)", "prɪˈzɛnt (verb)"],
    "content": ["ˈkɒntɛnt (noun)", "kənˈtɛnt (adj)"],
    "object": ["ˈɒbdʒɪkt (noun)", "əbˈdʒɛkt (verb)"],
    "resume": ["rɪˈzuːm (verb)", "ˈrɛzjʊmeɪ (CV)"],
    "bass": ["beɪs (music/low freq)", "bæs (fish)"],
    "minute": ["ˈmɪnɪt (time)", "maɪˈnjuːt (tiny)"],
    "project": ["ˈprɒdʒɛkt (noun)", "prəˈdʒɛkt (verb)"],
    "produce": ["prəˈdjuːs (verb)", "ˈprɒdjuːs (noun)"],
}

IGNORED_ACRONYMS = {"OK", "US", "UK", "EU", "AM", "PM", "TV", "PC", "ID"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_lexicon",
        "description": "Validate TTS pronunciation lexicon entries for duplicates, missing hints, and invalid characters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "description": "List of {grapheme, phoneme, alias, respelling, alphabet} dicts.",
                    "items": {"type": "object"},
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "scan_script_pronunciation",
        "description": "Scan a script for ambiguous homographs, undefined uppercase acronyms, and lexicon matches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["script"],
        },
    },
    {
        "name": "apply_lexicon_to_text",
        "description": "Apply pronunciation overrides to text using alias, ssml, or annotated output mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "entries": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": ["ssml", "alias", "annotated"], "default": "ssml"},
                "lang": {"type": "string", "default": "en-US"},
            },
            "required": ["text", "entries"],
        },
    },
    {
        "name": "export_pls_xml",
        "description": "Export a pronunciation lexicon as W3C Pronunciation Lexicon Specification (PLS 1.0) XML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "lang": {"type": "string", "default": "en-US"},
                "alphabet": {"type": "string", "default": "ipa"},
            },
            "required": ["entries"],
        },
    },
]


def _has_suspicious_ipa(phoneme: str) -> bool:
    return bool(re.search(r"[<>\"\\`]", phoneme))


def validate_lexicon(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit lexicon entries for completeness, uniqueness, and formatting sanity."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of lexicon dicts.")
    issues: list[dict[str, Any]] = []
    seen_graphemes: set[str] = set()
    valid_count = 0

    for idx, entry in enumerate(entries, start=1):
        graph = str(entry.get("grapheme", "")).strip()
        phoneme = str(entry.get("phoneme", "")).strip()
        alias = str(entry.get("alias", "")).strip()
        respell = str(entry.get("respelling", "")).strip()
        if not graph:
            issues.append({"entry": idx, "severity": "error", "code": "missing_grapheme", "detail": "Empty grapheme."})
            continue
        key = graph.lower()
        if key in seen_graphemes:
            issues.append({"entry": idx, "severity": "error", "code": "duplicate_grapheme", "detail": graph})
        else:
            seen_graphemes.add(key)

        if not (phoneme or alias or respell):
            issues.append({"entry": idx, "severity": "error", "code": "missing_pronunciation", "detail": graph})
            continue
        if phoneme and _has_suspicious_ipa(phoneme):
            issues.append({"entry": idx, "severity": "error", "code": "invalid_phoneme_chars", "detail": phoneme})
        if alias and alias.lower() == key:
            issues.append({"entry": idx, "severity": "warning", "code": "redundant_alias", "detail": graph})
        valid_count += 1

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "entry_count": len(entries),
        "valid_entry_count": valid_count,
        "error_count": error_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": error_count == 0,
        "issues": issues,
    }


def scan_script_pronunciation(
    script: str,
    entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Scan a voiceover script for homographs, undefined acronyms, and lexicon hits."""
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    lex_list = entries or []
    covered = {str(e.get("grapheme", "")).strip().lower() for e in lex_list if str(e.get("grapheme", "")).strip()}

    homograph_hits: list[dict[str, Any]] = []
    seen_homo: set[str] = set()
    for word in re.findall(r"\b[A-Za-z]+\b", script):
        low = word.lower()
        if low in HOMOGRAPHS and low not in seen_homo:
            seen_homo.add(low)
            homograph_hits.append(
                {
                    "word": low,
                    "readings": HOMOGRAPHS[low],
                    "covered_by_lexicon": low in covered,
                }
            )

    acronym_hits: list[dict[str, Any]] = []
    seen_acr: set[str] = set()
    for acr in re.findall(r"\b[A-Z][A-Z0-9]{1,7}\b", script):
        if acr in IGNORED_ACRONYMS or acr in seen_acr:
            continue
        seen_acr.add(acr)
        if acr.lower() not in covered:
            acronym_hits.append({"acronym": acr, "suggestion": "Add alias or spell-out entry."})

    matched_terms: list[str] = []
    for entry in lex_list:
        graph = str(entry.get("grapheme", "")).strip()
        if not graph:
            continue
        if re.search(rf"(?i)\b{re.escape(graph)}\b", script):
            matched_terms.append(graph)

    return {
        "homograph_count": len(homograph_hits),
        "homographs": homograph_hits,
        "undefined_acronym_count": len(acronym_hits),
        "undefined_acronyms": acronym_hits,
        "matched_lexicon_terms": matched_terms,
    }


def apply_lexicon_to_text(
    text: str,
    entries: list[dict[str, Any]],
    mode: str = "ssml",
    lang: str = "en-US",
) -> dict[str, Any]:
    """Apply pronunciation lexicon entries to text in ssml, alias, or annotated mode."""
    if mode not in ("ssml", "alias", "annotated"):
        raise ValueError(f"Unsupported mode: {mode}. Expected 'ssml', 'alias', or 'annotated'.")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")

    sorted_entries = sorted(
        (e for e in entries if str(e.get("grapheme", "")).strip()),
        key=lambda e: len(str(e["grapheme"])),
        reverse=True,
    )
    replacements = 0
    if not sorted_entries:
        rendered = (
            f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang={quoteattr(lang)}>'
            f"{escape(text)}</speak>"
            if mode == "ssml"
            else text
        )
        return {"mode": mode, "replacements": 0, "output": rendered}

    lookup = {str(e["grapheme"]).strip().lower(): e for e in sorted_entries}
    pattern = "|".join(re.escape(str(e["grapheme"]).strip()) for e in sorted_entries)
    full_pat = rf"(?i)\b(?:{pattern})\b"

    parts: list[str] = []
    pos = 0
    for hit in re.finditer(full_pat, text):
        if hit.start() > pos:
            chunk = text[pos : hit.start()]
            parts.append(escape(chunk) if mode == "ssml" else chunk)
        raw_word = hit.group(0)
        entry = lookup[raw_word.lower()]
        phoneme = str(entry.get("phoneme", "")).strip()
        alias = str(entry.get("alias", "")).strip()
        respell = str(entry.get("respelling", "")).strip()
        alphabet = str(entry.get("alphabet", "ipa")).strip().lower()
        if mode == "ssml":
            if phoneme:
                parts.append(f"<phoneme alphabet={quoteattr(alphabet)} ph={quoteattr(phoneme)}>{escape(raw_word)}</phoneme>")
            elif alias or respell:
                parts.append(f"<sub alias={quoteattr(alias or respell)}>{escape(raw_word)}</sub>")
            else:
                parts.append(escape(raw_word))
        elif mode == "alias":
            parts.append(alias or respell or raw_word)
        else:
            hint = f"/{phoneme}/" if phoneme else (alias or respell)
            parts.append(f"{raw_word} [{hint}]" if hint else raw_word)
        replacements += 1
        pos = hit.end()

    if pos < len(text):
        tail = text[pos:]
        parts.append(escape(tail) if mode == "ssml" else tail)

    body = "".join(parts)
    if mode == "ssml":
        body = (
            f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
            f"xml:lang={quoteattr(lang)}>{body}</speak>"
        )
    return {"mode": mode, "replacements": replacements, "output": body}


def export_pls_xml(
    entries: list[dict[str, Any]],
    lang: str = "en-US",
    alphabet: str = "ipa",
) -> dict[str, Any]:
    """Export a validated pronunciation lexicon to W3C PLS 1.0 XML."""
    check = validate_lexicon(entries)
    if not check["passed"]:
        raise ValueError(f"Lexicon failed validation with {check['error_count']} error(s).")

    ET.register_namespace("", PLS_NS)
    root = ET.Element(
        f"{{{PLS_NS}}}lexicon",
        {"version": "1.0", "alphabet": alphabet, "{http://www.w3.org/XML/1998/namespace}lang": lang},
    )
    for entry in entries:
        lexeme = ET.SubElement(root, f"{{{PLS_NS}}}lexeme")
        ET.SubElement(lexeme, f"{{{PLS_NS}}}grapheme").text = str(entry["grapheme"]).strip()
        if str(entry.get("phoneme", "")).strip():
            ET.SubElement(lexeme, f"{{{PLS_NS}}}phoneme").text = str(entry["phoneme"]).strip()
        if str(entry.get("alias", "")).strip():
            ET.SubElement(lexeme, f"{{{PLS_NS}}}alias").text = str(entry["alias"]).strip()
        elif str(entry.get("respelling", "")).strip():
            ET.SubElement(lexeme, f"{{{PLS_NS}}}alias").text = str(entry["respelling"]).strip()

    xml_str = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
    return {"entry_count": len(entries), "lang": lang, "alphabet": alphabet, "xml": xml_str}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for voice-glossary-ipa."""
    args = arguments or {}
    if name == "validate_lexicon":
        return validate_lexicon(**args)
    if name == "scan_script_pronunciation":
        return scan_script_pronunciation(**args)
    if name == "apply_lexicon_to_text":
        return apply_lexicon_to_text(**args)
    if name == "export_pls_xml":
        return export_pls_xml(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pronunciation Lexicon & Phoneme Hint Manager CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
