"""Pure-Python multilingual narration duration estimator and runtime budgeter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-audio-script-read"

# Base speaking rates (units per minute): WPM for en/es, CPM for zh/ja
_BASE_RATES: dict[str, dict[str, Any]] = {
    "en": {"unit": "words", "slow": 120.0, "normal": 145.0, "brisk": 175.0},
    "zh": {"unit": "chars", "slow": 175.0, "normal": 215.0, "brisk": 255.0},
    "ja": {"unit": "chars", "slow": 260.0, "normal": 310.0, "brisk": 360.0},
    "es": {"unit": "words", "slow": 130.0, "normal": 158.0, "brisk": 188.0},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_narration_time",
        "description": "Estimate spoken narration duration for EN, ZH, JA, or ES text including punctuation pause overhead.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "language": {"type": "string", "enum": ["auto", "en", "zh", "ja", "es"], "default": "auto"},
                "pace": {"type": "string", "enum": ["slow", "normal", "brisk"], "default": "normal"},
                "rate_override": {"type": "number"},
                "include_pauses": {"type": "boolean", "default": True},
            },
            "required": ["text"],
        },
    },
    {
        "name": "budget_script_sections",
        "description": "Compare structured or Markdown script sections against a target runtime and flag overrun sections.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sections": {"type": "array", "items": {"type": "object"}},
                "markdown_script": {"type": "string"},
                "target_duration_sec": {"type": "number"},
                "language": {"type": "string", "enum": ["auto", "en", "zh", "ja", "es"], "default": "auto"},
                "pace": {"type": "string", "enum": ["slow", "normal", "brisk"], "default": "normal"},
            },
            "required": ["target_duration_sec"],
        },
    },
    {
        "name": "compare_language_runtimes",
        "description": "Project speaking duration across EN, ZH, JA, and ES pace profiles for a given unit count or source text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "pace": {"type": "string", "enum": ["slow", "normal", "brisk"], "default": "normal"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "suggest_script_trims",
        "description": "Calculate exact per-section word/character cut targets to fit within a hard target duration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sections": {"type": "array", "items": {"type": "object"}},
                "markdown_script": {"type": "string"},
                "target_duration_sec": {"type": "number"},
                "language": {"type": "string", "enum": ["auto", "en", "zh", "ja", "es"], "default": "auto"},
                "pace": {"type": "string", "enum": ["slow", "normal", "brisk"], "default": "normal"},
            },
            "required": ["target_duration_sec"],
        },
    },
]


def _strip_stage_notes(text: str) -> str:
    cleaned = re.sub(r"\[[^\]]*\]", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _detect_language(text: str, language: str) -> str:
    if language in _BASE_RATES:
        return language
    if language != "auto":
        raise ValueError(f"Unsupported language: {language}")
    kana = len(re.findall(r"[\u3040-\u30ff]", text))
    han = len(re.findall(r"[\u4e00-\u9fff]", text))
    if kana >= 2:
        return "ja"
    if han >= 2:
        return "zh"
    if re.search(r"[áéíóúñü¿¡]", text.lower()):
        return "es"
    return "en"


def _count_spoken_units(text: str, lang: str) -> int:
    clean = _strip_stage_notes(text)
    if lang in {"zh", "ja"}:
        cjk_chars = len(re.findall(r"[\u4e00-\u9fff\u3040-\u30ff]", clean))
        latin_words = len(re.findall(r"[A-Za-z0-9]+", clean))
        return cjk_chars + latin_words
    return len(re.findall(r"[A-Za-z0-9'áéíóúñüÁÉÍÓÚÑÜ]+", clean)) + len(re.findall(r"[\u4e00-\u9fff]", clean))


def _estimate_pause_sec(text: str) -> float:
    clean = re.sub(r"\[[^\]]*\]", "", text)
    commas = len(re.findall(r"[,，;；、]", clean))
    stops = len(re.findall(r"[.!?。！？]+", clean))
    para_breaks = len(re.findall(r"\n\s*\n", text.strip()))
    return round(commas * 0.22 + stops * 0.48 + para_breaks * 0.75, 2)


def _format_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    m, rem = divmod(s, 60)
    return f"{m:02d}:{rem:02d}"


def _parse_markdown_sections(md: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    cur_title = "Opening"
    cur_lines: list[str] = []
    for raw in md.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^#{1,4}\s+(.+)$", raw.strip())
        if m:
            if cur_lines and "\n".join(cur_lines).strip():
                sections.append({"title": cur_title, "text": "\n".join(cur_lines).strip()})
            cur_title = m.group(1).strip()
            cur_lines = []
        else:
            cur_lines.append(raw)
    if cur_lines and "\n".join(cur_lines).strip():
        sections.append({"title": cur_title, "text": "\n".join(cur_lines).strip()})
    return sections


def _resolve_sections(sections: list[dict[str, Any]] | None, markdown_script: str | None) -> list[dict[str, Any]]:
    if sections is not None:
        if not isinstance(sections, list) or not sections:
            raise ValueError("sections must be a non-empty list.")
        out: list[dict[str, Any]] = []
        for idx, item in enumerate(sections):
            if not isinstance(item, dict) or "text" not in item:
                raise ValueError(f"sections[{idx}] must be an object with 'text'.")
            out.append(
                {
                    "title": str(item.get("title") or f"Section {idx + 1}"),
                    "text": str(item["text"]),
                    "budget_sec": float(item["budget_sec"]) if "budget_sec" in item and item["budget_sec"] is not None else None,
                }
            )
        return out
    if markdown_script and isinstance(markdown_script, str) and markdown_script.strip():
        parsed = _parse_markdown_sections(markdown_script)
        if not parsed:
            raise ValueError("No readable sections found in markdown_script.")
        return [{**s, "budget_sec": None} for s in parsed]
    raise ValueError("Provide either sections or markdown_script.")


def estimate_narration_time(
    text: str,
    language: str = "auto",
    pace: str = "normal",
    rate_override: float | None = None,
    include_pauses: bool = True,
) -> dict[str, Any]:
    """Estimate spoken narration duration for EN, ZH, JA, or ES script text."""
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    if pace not in {"slow", "normal", "brisk"}:
        raise ValueError(f"Unsupported pace: {pace}")
    lang = _detect_language(text, language)
    spec = _BASE_RATES[lang]
    rate = float(rate_override) if rate_override is not None else float(spec[pace])
    if rate <= 0.0:
        raise ValueError("Speaking rate must be positive.")

    units = _count_spoken_units(text, lang)
    speech_sec = (units / rate) * 60.0 if units else 0.0
    pause_sec = _estimate_pause_sec(text) if (include_pauses and units) else 0.0
    total_sec = speech_sec + pause_sec
    return {
        "language": lang,
        "unit": spec["unit"],
        "pace": pace,
        "rate_per_min": round(rate, 2),
        "spoken_units": units,
        "speech_duration_sec": round(speech_sec, 2),
        "pause_duration_sec": round(pause_sec, 2),
        "total_duration_sec": round(total_sec, 2),
        "total_duration_mmss": _format_mmss(total_sec),
    }


def budget_script_sections(
    target_duration_sec: float,
    sections: list[dict[str, Any]] | None = None,
    markdown_script: str | None = None,
    language: str = "auto",
    pace: str = "normal",
) -> dict[str, Any]:
    """Evaluate narration sections against a target runtime and flag overruns."""
    target = float(target_duration_sec)
    if target <= 0.0:
        raise ValueError("target_duration_sec must be positive.")
    resolved = _resolve_sections(sections, markdown_script)
    joined_text = " ".join(s["text"] for s in resolved)
    lang = _detect_language(joined_text, language)
    unit_name = _BASE_RATES[lang]["unit"]
    rate = float(_BASE_RATES[lang][pace])

    rows: list[dict[str, Any]] = []
    total_sec = 0.0
    overrun_sections: list[str] = []
    for sec in resolved:
        est = estimate_narration_time(sec["text"], language=lang, pace=pace, include_pauses=True)
        sec_dur = est["total_duration_sec"]
        total_sec += sec_dur
        budget = sec["budget_sec"]
        over_sec = round(sec_dur - budget, 2) if budget is not None else None
        is_over = (over_sec is not None and over_sec > 0.0)
        if is_over:
            overrun_sections.append(sec["title"])
        rows.append(
            {
                "title": sec["title"],
                "spoken_units": est["spoken_units"],
                "estimated_sec": sec_dur,
                "budget_sec": budget,
                "delta_sec": over_sec,
                "over_budget": is_over,
            }
        )

    delta = round(total_sec - target, 2)
    est_trim_units = max(0, int(round((delta / 60.0) * rate))) if delta > 0 else 0
    return {
        "language": lang,
        "unit": unit_name,
        "pace": pace,
        "target_duration_sec": target,
        "estimated_total_sec": round(total_sec, 2),
        "estimated_total_mmss": _format_mmss(total_sec),
        "delta_sec": delta,
        "within_budget": delta <= 0.0,
        "suggested_total_trim_units": est_trim_units,
        "overrun_sections": overrun_sections,
        "sections": rows,
    }


def compare_language_runtimes(text: str, pace: str = "normal") -> dict[str, Any]:
    """Estimate runtime across EN, ZH, JA, and ES speaking rates for comparison."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    if pace not in {"slow", "normal", "brisk"}:
        raise ValueError(f"Unsupported pace: {pace}")
    base_lang = _detect_language(text, "auto")
    base_est = estimate_narration_time(text, language=base_lang, pace=pace)
    # Approximate semantic length relative to English word count
    if base_lang == "en":
        en_equiv = float(base_est["spoken_units"])
    elif base_lang == "es":
        en_equiv = base_est["spoken_units"] / 1.15
    elif base_lang == "zh":
        en_equiv = base_est["spoken_units"] / 1.65
    else:  # ja
        en_equiv = base_est["spoken_units"] / 2.25

    multipliers = {"en": 1.0, "es": 1.15, "zh": 1.65, "ja": 2.25}
    projections: dict[str, dict[str, Any]] = {}
    for lang, spec in _BASE_RATES.items():
        est_units = max(1, int(round(en_equiv * multipliers[lang])))
        speech_sec = (est_units / float(spec[pace])) * 60.0
        total_sec = speech_sec + base_est["pause_duration_sec"]
        projections[lang] = {
            "unit": spec["unit"],
            "estimated_units": est_units,
            "rate_per_min": spec[pace],
            "estimated_sec": round(total_sec, 2),
            "estimated_mmss": _format_mmss(total_sec),
        }
    return {
        "source_language": base_lang,
        "pace": pace,
        "source_duration_sec": base_est["total_duration_sec"],
        "projections": projections,
    }


def suggest_script_trims(
    target_duration_sec: float,
    sections: list[dict[str, Any]] | None = None,
    markdown_script: str | None = None,
    language: str = "auto",
    pace: str = "normal",
) -> dict[str, Any]:
    """Compute proportional per-section unit cuts to hit target_duration_sec."""
    audit = budget_script_sections(
        target_duration_sec=target_duration_sec,
        sections=sections,
        markdown_script=markdown_script,
        language=language,
        pace=pace,
    )
    total_trim = audit["suggested_total_trim_units"]
    total_units = sum(s["spoken_units"] for s in audit["sections"])
    plans: list[dict[str, Any]] = []
    for sec in audit["sections"]:
        share = (sec["spoken_units"] / float(total_units)) if total_units > 0 else 0.0
        cut = int(round(total_trim * share)) if total_trim > 0 else 0
        plans.append(
            {
                "title": sec["title"],
                "current_units": sec["spoken_units"],
                "suggested_cut_units": cut,
                "target_units": max(0, sec["spoken_units"] - cut),
            }
        )
    return {
        "language": audit["language"],
        "unit": audit["unit"],
        "target_duration_sec": audit["target_duration_sec"],
        "estimated_total_sec": audit["estimated_total_sec"],
        "within_budget": audit["within_budget"],
        "total_cut_units": total_trim,
        "trim_plan": plans,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "estimate_narration_time":
        return estimate_narration_time(**args)
    if name == "budget_script_sections":
        return budget_script_sections(**args)
    if name == "compare_language_runtimes":
        return compare_language_runtimes(**args)
    if name == "suggest_script_trims":
        return suggest_script_trims(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multilingual Narration Timing & Budgeter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
