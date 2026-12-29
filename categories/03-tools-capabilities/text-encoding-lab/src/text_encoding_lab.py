"""Pure-stdlib Unicode inspector, anomaly detector, mojibake repairer, and escape converter."""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
import unicodedata
import urllib.parse
from typing import Any

PLUGIN_ID = "superai-text-encoding-lab"

_BIDI_CODES: frozenset[int] = frozenset({
    0x061C, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
    0x2066, 0x2067, 0x2068, 0x2069,
})

_ZERO_WIDTH_CODES: frozenset[int] = frozenset({
    0x00AD, 0x034F, 0x180E, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF,
})

_CONFUSABLES_MAP: dict[int, str] = {
    0x0430: "a", 0x0435: "e", 0x043E: "o", 0x0440: "p", 0x0441: "c",
    0x0443: "y", 0x0445: "x", 0x0456: "i", 0x0410: "A", 0x0412: "B",
    0x0415: "E", 0x041A: "K", 0x041C: "M", 0x041D: "H", 0x041E: "O",
    0x0420: "P", 0x0421: "C", 0x0422: "T", 0x0425: "X",
    0x03B1: "a", 0x03B5: "e", 0x03BF: "o", 0x03C1: "p", 0x0391: "A",
    0x0392: "B", 0x0395: "E", 0x039F: "O", 0x03A1: "P",
}

_SCHEMES = ("url", "url_plus", "html", "json", "csv", "punycode", "unicode_escape", "hex_bytes")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_unicode",
        "description": "Inspect codepoints, Unicode names, categories, scripts, byte lengths, and display width.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "max_chars": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "normalize_unicode",
        "description": "Normalize text using NFC, NFD, NFKC, or NFKD and report byte/codepoint deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "form": {"type": "string", "enum": ["NFC", "NFD", "NFKC", "NFKD"]},
            },
            "required": ["text"],
        },
    },
    {
        "name": "audit_text_anomalies",
        "description": "Detect control chars, invisible/bidi chars, mixed-script confusables, and mojibake.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "allow_common_whitespace": {"type": "boolean"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "convert_escape",
        "description": "Encode or decode text using url, url_plus, html, json, csv, punycode, unicode_escape, or hex_bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "scheme": {"type": "string", "enum": list(_SCHEMES)},
                "mode": {"type": "string", "enum": ["encode", "decode"]},
            },
            "required": ["text", "scheme", "mode"],
        },
    },
    {
        "name": "repair_mojibake",
        "description": "Attempt safe round-trip encoding repair for mojibake text and rank candidates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
]


def _classify_script(ch: str) -> str:
    cp = ord(ch)
    if cp < 0x80:
        return "Ascii" if ch.isalpha() else "Common"
    if 0x0080 <= cp <= 0x024F or 0x1E00 <= cp <= 0x1EFF:
        return "Latin"
    if 0x0370 <= cp <= 0x03FF:
        return "Greek"
    if 0x0400 <= cp <= 0x052F:
        return "Cyrillic"
    if 0x0590 <= cp <= 0x05FF:
        return "Hebrew"
    if 0x0600 <= cp <= 0x06FF:
        return "Arabic"
    if 0x3040 <= cp <= 0x309F:
        return "Hiragana"
    if 0x30A0 <= cp <= 0x30FF:
        return "Katakana"
    if 0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF:
        return "Han"
    if 0xAC00 <= cp <= 0xD7AF:
        return "Hangul"
    name = unicodedata.name(ch, "")
    for script in ("LATIN", "CYRILLIC", "GREEK", "CJK", "ARABIC", "HEBREW", "HIRAGANA", "KATAKANA", "HANGUL"):
        if script in name:
            return "Han" if script == "CJK" else script.title()
    return "Other"


def _char_display_width(ch: str) -> int:
    cat = unicodedata.category(ch)
    if cat in ("Mn", "Me", "Cf") or ord(ch) in _ZERO_WIDTH_CODES or ord(ch) in _BIDI_CODES:
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def inspect_unicode(text: str, max_chars: int = 200) -> dict[str, Any]:
    """Inspect codepoints, categories, scripts, UTF byte lengths, and display width."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if max_chars < 1 or max_chars > 2000:
        raise ValueError("max_chars must be between 1 and 2000")

    entries: list[dict[str, Any]] = []
    scripts: dict[str, int] = {}
    categories: dict[str, int] = {}
    display_width = 0

    for idx, ch in enumerate(text):
        cp = ord(ch)
        cat = unicodedata.category(ch)
        script = _classify_script(ch)
        scripts[script] = scripts.get(script, 0) + 1
        categories[cat] = categories.get(cat, 0) + 1
        display_width += _char_display_width(ch)
        if idx < max_chars:
            safe_repr = ch if ch.isprintable() and cp not in _ZERO_WIDTH_CODES and cp not in _BIDI_CODES else f"\\u{cp:04x}" if cp <= 0xFFFF else f"\\U{cp:08x}"
            entries.append({
                "index": idx,
                "char": safe_repr,
                "codepoint": f"U+{cp:04X}",
                "decimal": cp,
                "name": unicodedata.name(ch, "<UNNAMED>"),
                "category": cat,
                "script": script,
                "utf8_bytes": len(ch.encode("utf-8")),
                "width": _char_display_width(ch),
            })

    return {
        "codepoint_count": len(text),
        "utf8_bytes": len(text.encode("utf-8")),
        "utf16_bytes": len(text.encode("utf-16-le")),
        "utf32_bytes": len(text.encode("utf-32-le")),
        "display_width": display_width,
        "scripts": scripts,
        "categories": categories,
        "truncated": len(text) > max_chars,
        "characters": entries,
    }


def normalize_unicode(text: str, form: str = "NFC") -> dict[str, Any]:
    """Normalize text using NFC/NFD/NFKC/NFKD and return size deltas."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if form not in ("NFC", "NFD", "NFKC", "NFKD"):
        raise ValueError("form must be NFC, NFD, NFKC, or NFKD")
    out = unicodedata.normalize(form, text)
    return {
        "form": form,
        "changed": out != text,
        "before_codepoints": len(text),
        "after_codepoints": len(out),
        "before_utf8_bytes": len(text.encode("utf-8")),
        "after_utf8_bytes": len(out.encode("utf-8")),
        "normalized": out,
    }


def _mojibake_score(text: str) -> int:
    """Higher score indicates more likely garbled mojibake."""
    score = 0
    for ch in text:
        cp = ord(ch)
        if cp == 0xFFFD:
            score += 6
        elif 0x00C2 <= cp <= 0x00C3 or cp in (0x00E2, 0x00E6, 0x00E7, 0x00E8, 0x00E9, 0x00EF):
            score += 2
        elif 0x0080 <= cp <= 0x009F:
            score += 4
        elif ch in ("\u00c3", "\u00c2", "\u00e2"):
            score += 2
    return score


def _readability_score(text: str) -> float:
    if not text:
        return 0.0
    total = 0.0
    for ch in text:
        cp = ord(ch)
        cat = unicodedata.category(ch)
        if cp == 0xFFFD or (cat == "Cc" and ch not in ("\n", "\r", "\t")):
            total -= 5.0
        elif 0x0080 <= cp <= 0x009F:
            total -= 4.0
        elif 0xFF65 <= cp <= 0xFF9F:
            total -= 2.0
        elif _classify_script(ch) in ("Ascii", "Han", "Hiragana", "Katakana", "Hangul"):
            total += 2.0
        elif ch.isalpha() and cp < 0x0250:
            total += 2.0
        elif ch.isspace():
            total += 0.5
    mean_score = total / len(text)
    return round(mean_score - (_mojibake_score(text) / len(text)) * 1.5, 4)


def repair_mojibake(text: str) -> dict[str, Any]:
    """Attempt safe round-trip encoding repair for common mojibake patterns."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    base_score = _readability_score(text)
    pairs = (
        ("latin-1", "utf-8", 1.5),
        ("cp1252", "utf-8", 1.3),
        ("latin-1", "gb18030", 0.2),
        ("latin-1", "shift_jis", 0.0),
        ("cp1252", "gb18030", 0.1),
    )
    candidates: list[dict[str, Any]] = []
    seen: set[str] = {text}
    for enc, dec, bonus in pairs:
        try:
            raw = text.encode(enc)
            fixed = raw.decode(dec)
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if fixed in seen:
            continue
        seen.add(fixed)
        valid_utf8_bonus = bonus if (dec != "utf-8" or len(fixed) < len(text)) else 0.0
        cand_score = round(_readability_score(fixed) + valid_utf8_bonus, 4)
        delta = round(cand_score - base_score, 4)
        if delta > 0:
            candidates.append({
                "strategy": f"{enc}->{dec}",
                "repaired": fixed,
                "score": cand_score,
                "improvement": delta,
            })
    candidates.sort(key=lambda c: c["improvement"], reverse=True)
    return {
        "likely_mojibake": len(candidates) > 0 or _mojibake_score(text) >= 4,
        "base_score": base_score,
        "best_candidate": candidates[0] if candidates else None,
        "candidates": candidates,
    }


def audit_text_anomalies(text: str, allow_common_whitespace: bool = True) -> dict[str, Any]:
    """Detect control chars, zero-width/bidi format chars, mixed-script confusables, and mojibake."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    control_chars: list[dict[str, Any]] = []
    invisible_chars: list[dict[str, Any]] = []
    bidi_chars: list[dict[str, Any]] = []

    for idx, ch in enumerate(text):
        cp = ord(ch)
        cat = unicodedata.category(ch)
        if cp in _BIDI_CODES:
            bidi_chars.append({"index": idx, "codepoint": f"U+{cp:04X}", "name": unicodedata.name(ch, "<BIDI>")})
        elif cp in _ZERO_WIDTH_CODES or cat == "Cf":
            invisible_chars.append({"index": idx, "codepoint": f"U+{cp:04X}", "name": unicodedata.name(ch, "<FORMAT>")})
        elif cat == "Cc":
            if allow_common_whitespace and ch in ("\n", "\r", "\t"):
                continue
            control_chars.append({"index": idx, "codepoint": f"U+{cp:04X}", "name": unicodedata.name(ch, "<CTRL>")})

    confusable_words: list[dict[str, Any]] = []
    for match in re.finditer(r"[^\s\d.,;:!?()\[\]{}<>\"'`/\\|=+*&^%$#@~-]+", text):
        token = match.group(0)
        scripts = {_classify_script(ch) for ch in token if ch.isalpha()}
        norm_scripts = {("Latin" if s == "Ascii" else s) for s in scripts}
        if len(norm_scripts) > 1 and "Latin" in norm_scripts and norm_scripts & {"Cyrillic", "Greek"}:
            skeleton = "".join(_CONFUSABLES_MAP.get(ord(ch), ch) for ch in token)
            confusable_words.append({
                "index": match.start(),
                "token": token,
                "scripts": sorted(norm_scripts),
                "ascii_skeleton": skeleton,
            })

    mojibake = repair_mojibake(text)
    total_issues = len(control_chars) + len(invisible_chars) + len(bidi_chars) + len(confusable_words) + (
        1 if mojibake["likely_mojibake"] else 0
    )
    return {
        "clean": total_issues == 0,
        "issue_count": total_issues,
        "control_chars": control_chars,
        "invisible_chars": invisible_chars,
        "bidi_chars": bidi_chars,
        "confusable_words": confusable_words,
        "mojibake": mojibake,
    }


def convert_escape(text: str, scheme: str, mode: str) -> dict[str, Any]:
    """Encode or decode text using standard escaping schemes."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if scheme not in _SCHEMES:
        raise ValueError(f"scheme must be one of {_SCHEMES}")
    if mode not in ("encode", "decode"):
        raise ValueError("mode must be 'encode' or 'decode'")

    if scheme == "url":
        out = urllib.parse.quote(text, safe="") if mode == "encode" else urllib.parse.unquote(text)
    elif scheme == "url_plus":
        out = urllib.parse.quote_plus(text) if mode == "encode" else urllib.parse.unquote_plus(text)
    elif scheme == "html":
        out = html.escape(text, quote=True) if mode == "encode" else html.unescape(text)
    elif scheme == "json":
        if mode == "encode":
            out = json.dumps(text, ensure_ascii=False)
        else:
            parsed = json.loads(text)
            if not isinstance(parsed, str):
                raise ValueError("JSON decode input must be a quoted JSON string")
            out = parsed
    elif scheme == "csv":
        if mode == "encode":
            buf = io.StringIO()
            csv.writer(buf, lineterminator="").writerow([text])
            out = buf.getvalue()
        else:
            row = next(csv.reader(io.StringIO(text)), [""])
            out = row[0] if row else ""
    elif scheme == "punycode":
        if mode == "encode":
            out = text.encode("idna").decode("ascii")
        else:
            out = text.encode("ascii").decode("idna")
    elif scheme == "unicode_escape":
        if mode == "encode":
            parts = []
            for ch in text:
                cp = ord(ch)
                if 0x20 <= cp <= 0x7E and ch != "\\":
                    parts.append(ch)
                elif cp <= 0xFFFF:
                    parts.append(f"\\u{cp:04x}")
                else:
                    parts.append(f"\\U{cp:08x}")
            out = "".join(parts)
        else:
            def replace_u(m: re.Match[str]) -> str:
                return chr(int(m.group(1), 16))

            out = re.sub(r"\\u([0-9a-fA-F]{4})", replace_u, text)
            out = re.sub(r"\\U([0-9a-fA-F]{8})", replace_u, out)
    else:  # hex_bytes
        if mode == "encode":
            out = text.encode("utf-8").hex(" ")
        else:
            cleaned = re.sub(r"\s+", "", text)
            if len(cleaned) % 2 != 0:
                raise ValueError("Hex byte string must have an even number of hex digits")
            out = bytes.fromhex(cleaned).decode("utf-8")

    return {"scheme": scheme, "mode": mode, "input_length": len(text), "output_length": len(out), "output": out}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "inspect_unicode":
            res = inspect_unicode(text=args["text"], max_chars=int(args.get("max_chars", 200)))
        elif tool_name == "normalize_unicode":
            res = normalize_unicode(text=args["text"], form=str(args.get("form", "NFC")))
        elif tool_name == "audit_text_anomalies":
            res = audit_text_anomalies(
                text=args["text"],
                allow_common_whitespace=bool(args.get("allow_common_whitespace", True)),
            )
        elif tool_name == "convert_escape":
            res = convert_escape(
                text=args["text"],
                scheme=str(args["scheme"]),
                mode=str(args["mode"]),
            )
        elif tool_name == "repair_mojibake":
            res = repair_mojibake(text=args["text"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError, UnicodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Character encoding & Unicode workbench")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
