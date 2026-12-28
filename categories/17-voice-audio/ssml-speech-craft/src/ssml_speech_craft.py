"""SSML Prosody & Speech Script Builder using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any
from xml.sax.saxutils import escape, quoteattr

PLUGIN_ID = "superai-ssml-speech-craft"

ALLOWED_TAGS = {
    "speak",
    "voice",
    "prosody",
    "emphasis",
    "break",
    "say-as",
    "phoneme",
    "p",
    "s",
    "sub",
    "lang",
    "mark",
    "audio",
}

VALID_EMPHASIS_LEVELS = {"strong", "moderate", "reduced", "none"}
VALID_BREAK_STRENGTHS = {"none", "x-weak", "weak", "medium", "strong", "x-strong"}
VALID_SAY_AS = {
    "characters",
    "spell-out",
    "cardinal",
    "ordinal",
    "digits",
    "date",
    "time",
    "telephone",
    "address",
    "unit",
    "currency",
    "fraction",
}
NAMED_RATES = {
    "x-slow": 0.6,
    "slow": 0.8,
    "medium": 1.0,
    "fast": 1.25,
    "x-fast": 1.5,
}
VALID_VOLUMES = {"silent", "x-soft", "soft", "medium", "loud", "x-loud"}
VALID_PITCHES = {"x-low", "low", "medium", "high", "x-high", "default"}
VALID_PHONEME_ALPHABETS = {"ipa", "x-sampa", "sapi", "pinyin"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_ssml",
        "description": "Build safe XML-escaped W3C SSML 1.0 from structured speech segments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {
                    "type": "array",
                    "description": "List of {type: text|break|emphasis|prosody|say_as|phoneme|sub, ...} objects.",
                    "items": {"type": "object"},
                },
                "lang": {"type": "string", "default": "en-US"},
                "voice": {"type": "string"},
                "default_rate": {"type": "string"},
                "default_pitch": {"type": "string"},
            },
            "required": ["segments"],
        },
    },
    {
        "name": "compile_script_to_ssml",
        "description": "Compile inline markup ([pause:500ms], *emphasis*, [rate:slow]...[/rate], [say:digits]...[/say]) to SSML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "lang": {"type": "string", "default": "en-US"},
                "voice": {"type": "string"},
                "paragraph_break_ms": {"type": "integer", "default": 450},
            },
            "required": ["script"],
        },
    },
    {
        "name": "estimate_ssml_duration",
        "description": "Estimate spoken duration of an SSML document considering breaks and prosody rates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ssml": {"type": "string"},
                "en_wpm": {"type": "number", "default": 150.0},
                "zh_cpm": {"type": "number", "default": 240.0},
            },
            "required": ["ssml"],
        },
    },
    {
        "name": "validate_ssml",
        "description": "Validate SSML XML well-formedness, allowed tags, break durations, and attribute values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ssml": {"type": "string"},
                "max_break_ms": {"type": "integer", "default": 5000},
            },
            "required": ["ssml"],
        },
    },
]


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _parse_time_ms(raw: str) -> int | None:
    text = raw.strip().lower()
    hit_ms = re.fullmatch(r"(\d+(?:\.\d+)?)ms", text)
    if hit_ms:
        return int(round(float(hit_ms.group(1))))
    hit_s = re.fullmatch(r"(\d+(?:\.\d+)?)s", text)
    if hit_s:
        return int(round(float(hit_s.group(1)) * 1000.0))
    return None


def _rate_multiplier(rate: str | None) -> float:
    if not rate:
        return 1.0
    text = rate.strip().lower()
    if text in NAMED_RATES:
        return NAMED_RATES[text]
    hit_pct = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)%", text)
    if hit_pct:
        val = float(hit_pct.group(1))
        if text.startswith(("+", "-")):
            return max(0.25, min(3.0, 1.0 + val / 100.0))
        return max(0.25, min(3.0, val / 100.0))
    try:
        num = float(text)
        return max(0.25, min(3.0, num))
    except ValueError:
        return 1.0


def _valid_pitch(value: str) -> bool:
    low = value.strip().lower()
    if low in VALID_PITCHES:
        return True
    return bool(re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:%|st|hz)", low))


def _valid_volume(value: str) -> bool:
    low = value.strip().lower()
    if low in VALID_VOLUMES:
        return True
    return bool(re.fullmatch(r"[+-]?\d+(?:\.\d+)?db", low))


def _valid_rate(value: str) -> bool:
    low = value.strip().lower()
    if low in NAMED_RATES:
        return True
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?%", low):
        return True
    return bool(re.fullmatch(r"\d+(?:\.\d+)?", low))


def _render_segment(seg: dict[str, Any]) -> str:
    kind = str(seg.get("type", "text")).strip().lower()
    if kind == "text":
        return escape(str(seg.get("text", "")))
    if kind == "break":
        attrs: list[str] = []
        if seg.get("time_ms") is not None:
            ms = max(0, int(seg["time_ms"]))
            attrs.append(f'time="{ms}ms"')
        elif seg.get("strength"):
            strength = str(seg["strength"]).strip().lower()
            if strength not in VALID_BREAK_STRENGTHS:
                raise ValueError(f"Invalid break strength: {strength}")
            attrs.append(f"strength={quoteattr(strength)}")
        else:
            attrs.append('time="300ms"')
        return f"<break {' '.join(attrs)}/>"
    if kind == "emphasis":
        level = str(seg.get("level", "moderate")).strip().lower()
        if level not in VALID_EMPHASIS_LEVELS:
            raise ValueError(f"Invalid emphasis level: {level}")
        return f"<emphasis level={quoteattr(level)}>{escape(str(seg.get('text', '')))}</emphasis>"
    if kind == "prosody":
        attrs = []
        for key in ("rate", "pitch", "volume"):
            if seg.get(key) is not None and str(seg[key]).strip():
                attrs.append(f"{key}={quoteattr(str(seg[key]).strip())}")
        inner = escape(str(seg.get("text", "")))
        return f"<prosody {' '.join(attrs)}>{inner}</prosody>" if attrs else inner
    if kind == "say_as":
        interp = str(seg.get("interpret_as", "characters")).strip().lower()
        if interp not in VALID_SAY_AS:
            raise ValueError(f"Invalid interpret_as: {interp}")
        attrs = [f"interpret-as={quoteattr(interp)}"]
        if seg.get("format"):
            attrs.append(f"format={quoteattr(str(seg['format']).strip())}")
        return f"<say-as {' '.join(attrs)}>{escape(str(seg.get('text', '')))}</say-as>"
    if kind == "phoneme":
        alphabet = str(seg.get("alphabet", "ipa")).strip().lower()
        if alphabet not in VALID_PHONEME_ALPHABETS:
            raise ValueError(f"Invalid phoneme alphabet: {alphabet}")
        ph = str(seg.get("ph", "")).strip()
        if not ph:
            raise ValueError("phoneme segment requires non-empty 'ph' attribute.")
        return f"<phoneme alphabet={quoteattr(alphabet)} ph={quoteattr(ph)}>{escape(str(seg.get('text', '')))}</phoneme>"
    if kind == "sub":
        alias = str(seg.get("alias", "")).strip()
        if not alias:
            raise ValueError("sub segment requires non-empty 'alias'.")
        return f"<sub alias={quoteattr(alias)}>{escape(str(seg.get('text', '')))}</sub>"
    raise ValueError(f"Unsupported SSML segment type: {kind}")


def build_ssml(
    segments: list[dict[str, Any]],
    lang: str = "en-US",
    voice: str | None = None,
    default_rate: str | None = None,
    default_pitch: str | None = None,
) -> dict[str, Any]:
    """Build safe XML-escaped W3C SSML 1.0 from structured segment dicts."""
    if not segments:
        raise ValueError("segments must be a non-empty list.")
    inner = "".join(_render_segment(seg) for seg in segments)
    if default_rate or default_pitch:
        p_attrs: list[str] = []
        if default_rate:
            p_attrs.append(f"rate={quoteattr(default_rate)}")
        if default_pitch:
            p_attrs.append(f"pitch={quoteattr(default_pitch)}")
        inner = f"<prosody {' '.join(p_attrs)}>{inner}</prosody>"
    if voice:
        inner = f"<voice name={quoteattr(voice)}>{inner}</voice>"
    ssml = (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        f"xml:lang={quoteattr(lang)}>{inner}</speak>"
    )
    est = estimate_ssml_duration(ssml)
    return {
        "ssml": ssml,
        "segment_count": len(segments),
        "estimated_duration_sec": est["total_duration_sec"],
    }


def _compile_inline_markup(text: str) -> str:
    token_pat = (
        r"\[pause:(?P<pause>[^\]]+)\]"
        r"|\[say:(?P<say_type>[a-z\-]+)\](?P<say_text>.*?)\[/say\]"
        r"|\[rate:(?P<rate_val>[^\]]+)\](?P<rate_text>.*?)\[/rate\]"
        r"|\[ph:(?P<ph_val>[^\]]+)\](?P<ph_text>.*?)\[/ph\]"
        r"|\*(?P<emph>[^*\n]+)\*"
    )
    parts: list[str] = []
    pos = 0
    for hit in re.finditer(token_pat, text, flags=re.DOTALL):
        if hit.start() > pos:
            parts.append(escape(text[pos : hit.start()]))
        if hit.group("pause") is not None:
            raw_pause = hit.group("pause").strip()
            ms = _parse_time_ms(raw_pause)
            if ms is not None:
                parts.append(f'<break time="{ms}ms"/>')
            elif raw_pause.lower() in VALID_BREAK_STRENGTHS:
                parts.append(f"<break strength={quoteattr(raw_pause.lower())}/>")
            else:
                parts.append('<break time="300ms"/>')
        elif hit.group("say_type") is not None:
            say_type = hit.group("say_type").strip().lower()
            if say_type not in VALID_SAY_AS:
                say_type = "characters"
            parts.append(
                f"<say-as interpret-as={quoteattr(say_type)}>{escape(hit.group('say_text'))}</say-as>"
            )
        elif hit.group("rate_val") is not None:
            rate_val = hit.group("rate_val").strip()
            parts.append(
                f"<prosody rate={quoteattr(rate_val)}>{escape(hit.group('rate_text'))}</prosody>"
            )
        elif hit.group("ph_val") is not None:
            parts.append(
                f'<phoneme alphabet="ipa" ph={quoteattr(hit.group("ph_val").strip())}>'
                f"{escape(hit.group('ph_text'))}</phoneme>"
            )
        elif hit.group("emph") is not None:
            parts.append(f'<emphasis level="moderate">{escape(hit.group("emph"))}</emphasis>')
        pos = hit.end()
    if pos < len(text):
        parts.append(escape(text[pos:]))
    return "".join(parts)


def compile_script_to_ssml(
    script: str,
    lang: str = "en-US",
    voice: str | None = None,
    paragraph_break_ms: int = 450,
) -> dict[str, Any]:
    """Compile lightweight human-readable voiceover markup into safe SSML."""
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", script.strip()) if p.strip()]
    compiled_blocks: list[str] = []
    for para in paragraphs:
        single = re.sub(r"\s+", " ", para)
        compiled_blocks.append(f"<p>{_compile_inline_markup(single)}</p>")
    joiner = f'<break time="{max(0, int(paragraph_break_ms))}ms"/>' if paragraph_break_ms > 0 else ""
    inner = joiner.join(compiled_blocks)
    if voice:
        inner = f"<voice name={quoteattr(voice)}>{inner}</voice>"
    ssml = (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        f"xml:lang={quoteattr(lang)}>{inner}</speak>"
    )
    est = estimate_ssml_duration(ssml)
    return {
        "ssml": ssml,
        "paragraph_count": len(paragraphs),
        "estimated_duration_sec": est["total_duration_sec"],
    }


def _parse_ssml_root(ssml: str) -> ET.Element:
    if not isinstance(ssml, str) or not ssml.strip():
        raise ValueError("ssml must be a non-empty XML string.")
    raw = ssml.lstrip("\ufeff")
    if "<!DOCTYPE" in raw.upper() or "<!ENTITY" in raw.upper():
        raise ValueError("DOCTYPE/ENTITY declarations are not permitted.")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SSML XML: {exc}") from exc
    if _local_tag(root.tag).lower() != "speak":
        raise ValueError(f"Root SSML element must be <speak>, got <{_local_tag(root.tag)}>.")
    return root


def _score_text_duration(text: str, en_wpm: float, zh_cpm: float, rate: float) -> tuple[float, int, int]:
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_words = len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text))
    punct_pause = len(re.findall(r"[,.!?;:，。！？；：]", text)) * 0.14
    raw_sec = (en_words / (en_wpm / 60.0)) + (cjk_chars / (zh_cpm / 60.0))
    return (raw_sec / max(0.25, rate)) + punct_pause, en_words, cjk_chars


def estimate_ssml_duration(
    ssml: str,
    en_wpm: float = 150.0,
    zh_cpm: float = 240.0,
) -> dict[str, Any]:
    """Estimate total spoken duration of an SSML document including breaks and prosody rate."""
    if en_wpm <= 0 or zh_cpm <= 0:
        raise ValueError("en_wpm and zh_cpm must be positive.")
    root = _parse_ssml_root(ssml)
    totals = {"speech_sec": 0.0, "break_ms": 0, "en_words": 0, "cjk_chars": 0}
    strength_ms = {
        "none": 0,
        "x-weak": 120,
        "weak": 220,
        "medium": 400,
        "strong": 700,
        "x-strong": 1000,
    }

    def walk(node: ET.Element, cur_rate: float) -> None:
        tag = _local_tag(node.tag).lower()
        next_rate = cur_rate
        if tag == "prosody" and node.attrib.get("rate"):
            next_rate = cur_rate * _rate_multiplier(node.attrib["rate"])
        if tag == "break":
            if node.attrib.get("time"):
                ms = _parse_time_ms(node.attrib["time"])
                if ms is not None:
                    totals["break_ms"] += ms
            elif node.attrib.get("strength"):
                totals["break_ms"] += strength_ms.get(node.attrib["strength"].strip().lower(), 350)
            else:
                totals["break_ms"] += 350
        elif tag == "sub" and node.attrib.get("alias"):
            sec, w, c = _score_text_duration(node.attrib["alias"], en_wpm, zh_cpm, next_rate)
            totals["speech_sec"] += sec
            totals["en_words"] += w
            totals["cjk_chars"] += c
        else:
            if node.text:
                sec, w, c = _score_text_duration(node.text, en_wpm, zh_cpm, next_rate)
                totals["speech_sec"] += sec
                totals["en_words"] += w
                totals["cjk_chars"] += c
            for child in node:
                walk(child, next_rate)
                if child.tail:
                    sec, w, c = _score_text_duration(child.tail, en_wpm, zh_cpm, next_rate)
                    totals["speech_sec"] += sec
                    totals["en_words"] += w
                    totals["cjk_chars"] += c

    walk(root, 1.0)
    break_sec = totals["break_ms"] / 1000.0
    total_sec = totals["speech_sec"] + break_sec
    return {
        "total_duration_sec": round(total_sec, 2),
        "speech_duration_sec": round(totals["speech_sec"], 2),
        "break_duration_sec": round(break_sec, 2),
        "en_word_count": totals["en_words"],
        "cjk_char_count": totals["cjk_chars"],
    }


def validate_ssml(ssml: str, max_break_ms: int = 5000) -> dict[str, Any]:
    """Validate SSML XML well-formedness, allowed tags, attributes, and break limits."""
    root = _parse_ssml_root(ssml)
    issues: list[dict[str, str]] = []
    tag_count = 0

    def visit(node: ET.Element, prosody_depth: int) -> None:
        nonlocal tag_count
        tag_count += 1
        tag = _local_tag(node.tag).lower()
        if tag not in ALLOWED_TAGS:
            issues.append({"severity": "error", "code": "unsupported_tag", "detail": f"<{tag}>"})

        next_prosody = prosody_depth
        if tag == "prosody":
            next_prosody += 1
            if next_prosody > 2:
                issues.append({"severity": "warning", "code": "deep_nested_prosody", "detail": f"depth={next_prosody}"})
            if node.attrib.get("rate") and not _valid_rate(node.attrib["rate"]):
                issues.append({"severity": "error", "code": "invalid_rate", "detail": node.attrib["rate"]})
            if node.attrib.get("pitch") and not _valid_pitch(node.attrib["pitch"]):
                issues.append({"severity": "error", "code": "invalid_pitch", "detail": node.attrib["pitch"]})
            if node.attrib.get("volume") and not _valid_volume(node.attrib["volume"]):
                issues.append({"severity": "error", "code": "invalid_volume", "detail": node.attrib["volume"]})
        elif tag == "break":
            if node.attrib.get("time"):
                ms = _parse_time_ms(node.attrib["time"])
                if ms is None:
                    issues.append({"severity": "error", "code": "invalid_break_time", "detail": node.attrib["time"]})
                elif ms > max_break_ms:
                    issues.append({"severity": "warning", "code": "break_too_long", "detail": f"{ms}ms>{max_break_ms}ms"})
            if node.attrib.get("strength") and node.attrib["strength"].strip().lower() not in VALID_BREAK_STRENGTHS:
                issues.append({"severity": "error", "code": "invalid_break_strength", "detail": node.attrib["strength"]})
        elif tag == "emphasis":
            lvl = node.attrib.get("level", "").strip().lower()
            if lvl and lvl not in VALID_EMPHASIS_LEVELS:
                issues.append({"severity": "error", "code": "invalid_emphasis_level", "detail": lvl})
        elif tag == "say-as":
            interp = node.attrib.get("interpret-as", "").strip().lower()
            if interp not in VALID_SAY_AS:
                issues.append({"severity": "error", "code": "invalid_say_as", "detail": interp or "<missing>"})
        elif tag == "phoneme":
            alpha = node.attrib.get("alphabet", "").strip().lower()
            if alpha and alpha not in VALID_PHONEME_ALPHABETS:
                issues.append({"severity": "warning", "code": "unknown_phoneme_alphabet", "detail": alpha})
            if not node.attrib.get("ph", "").strip():
                issues.append({"severity": "error", "code": "missing_phoneme_ph", "detail": "<phoneme> requires ph"})
        elif tag == "sub":
            if not node.attrib.get("alias", "").strip():
                issues.append({"severity": "error", "code": "missing_sub_alias", "detail": "<sub> requires alias"})

        for child in node:
            visit(child, next_prosody)

    visit(root, 0)
    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "tag_count": tag_count,
        "error_count": error_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": error_count == 0,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for ssml-speech-craft."""
    args = arguments or {}
    if name == "build_ssml":
        return build_ssml(**args)
    if name == "compile_script_to_ssml":
        return compile_script_to_ssml(**args)
    if name == "estimate_ssml_duration":
        return estimate_ssml_duration(**args)
    if name == "validate_ssml":
        return validate_ssml(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SSML Prosody & Speech Script Builder CLI")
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
