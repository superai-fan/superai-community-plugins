"""Voice Script Lint: WPM duration, breath-length sentences, jargon/fillers, and visual-callout cadence."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-voice-script-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_script_duration",
        "description": "Estimate spoken duration for a bilingual EN/ZH script excluding bracketed stage/visual cues.",
        "parameters": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Spoken script text."},
                "words_per_min": {"type": "number", "description": "English WPM speaking rate (default 145)."},
                "cjk_chars_per_min": {"type": "number", "description": "Chinese chars/min speaking rate (default 210)."},
            },
            "required": ["script"],
        },
    },
    {
        "name": "flag_long_breath_sentences",
        "description": "Detect sentences that exceed a comfortable single-breath spoken length.",
        "parameters": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Spoken script text."},
                "max_words": {"type": "integer", "description": "Max EN-equivalent words per sentence (default 26)."},
            },
            "required": ["script"],
        },
    },
    {
        "name": "audit_jargon_and_fillers",
        "description": "Measure uppercase acronym/jargon density and spoken filler phrases across a script.",
        "parameters": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Spoken script text."},
                "jargon_terms": {"type": "array", "description": "Optional domain jargon list to track."},
            },
            "required": ["script"],
        },
    },
    {
        "name": "check_visual_callout_cadence",
        "description": "Evaluate spacing between visual cues ([SLIDE], [DEMO], [CHART], [B-ROLL]) against a target gap.",
        "parameters": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Spoken script text with bracketed visual cues."},
                "target_max_gap_sec": {"type": "number", "description": "Max recommended seconds between cues (default 45)."},
                "words_per_min": {"type": "number", "description": "Speaking rate (default 145)."},
            },
            "required": ["script"],
        },
    },
    {
        "name": "render_script_lint_report",
        "description": "Render combined Markdown or JSON spoken-script pacing and clarity report.",
        "parameters": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Spoken script text."},
                "words_per_min": {"type": "number", "description": "Speaking rate (default 145)."},
                "target_max_gap_sec": {"type": "number", "description": "Max cue gap seconds (default 45)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["script"],
        },
    },
]

_STAGE_CUE_RE = re.compile(r"\[[^\]]{1,48}\]")
_VISUAL_CUE_RE = re.compile(r"\[(?:SLIDE|DEMO|CHART|GRAPH|VIDEO|B-ROLL|VISUAL|SCREEN|CUT|SHOW|画面|切图|演示|图表)[^\]]*\]", re.IGNORECASE)
_PAUSE_CUE_RE = re.compile(r"\[(?:PAUSE|BEAT|STOP|停顿)[^\]]*\]", re.IGNORECASE)
_LATIN_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_ACRONYM_RE = re.compile(r"\b[A-Z]{2,6}\b")
_FILLER_RE = re.compile(r"(?:\b(?:basically|actually|literally|sort\s+of|kind\s+of|you\s+know|um+|uh+|like\s+really)\b|其实|然后|就是说|那个|嗯+|呃+)", re.IGNORECASE)


def _strip_cues(script: str) -> str:
    return _STAGE_CUE_RE.sub(" ", script)


def _equiv_units(text: str) -> tuple[int, int, float]:
    words = len(_LATIN_WORD_RE.findall(text))
    cjk = len(_CJK_CHAR_RE.findall(text))
    return words, cjk, words + (cjk / 1.5)


def estimate_script_duration(
    script: str,
    words_per_min: float = 145.0,
    cjk_chars_per_min: float = 210.0,
) -> dict[str, Any]:
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    wpm = max(60.0, float(words_per_min))
    cpm = max(80.0, float(cjk_chars_per_min))
    spoken = _strip_cues(script)
    words = len(_LATIN_WORD_RE.findall(spoken))
    cjk = len(_CJK_CHAR_RE.findall(spoken))
    pause_cues = len(_PAUSE_CUE_RE.findall(script))
    visual_cues = len(_VISUAL_CUE_RE.findall(script))
    dur_sec = (words / wpm) * 60.0 + (cjk / cpm) * 60.0 + pause_cues * 1.5
    mins = int(dur_sec // 60)
    secs = int(round(dur_sec % 60))
    return {
        "word_count": words,
        "cjk_char_count": cjk,
        "pause_cue_count": pause_cues,
        "visual_cue_count": visual_cues,
        "duration_sec": round(dur_sec, 1),
        "formatted_duration": f"{mins:02d}:{secs:02d}",
        "words_per_min": wpm,
    }


def flag_long_breath_sentences(script: str, max_words: int = 26) -> dict[str, Any]:
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    spoken = _strip_cues(script)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？\n])\s*", spoken) if len(s.strip()) >= 3]
    limit = max(8, int(max_words))
    flagged: list[dict[str, Any]] = []
    for idx, sent in enumerate(sentences, start=1):
        en_w, cjk_c, eq = _equiv_units(sent)
        if eq > limit:
            flagged.append({
                "sentence_index": idx,
                "equiv_words": round(eq, 1),
                "word_count": en_w,
                "cjk_chars": cjk_c,
                "preview": sent[:110],
                "suggestion": "Split into two crisp sentences or insert a [PAUSE] cue.",
            })
    return {
        "sentence_count": len(sentences),
        "flagged_count": len(flagged),
        "breath_ok_ratio": round((len(sentences) - len(flagged)) / max(1, len(sentences)), 3),
        "flagged": flagged,
    }


def audit_jargon_and_fillers(script: str, jargon_terms: list[str] | None = None) -> dict[str, Any]:
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    spoken = _strip_cues(script)
    _, _, eq_total = _equiv_units(spoken)
    acronyms = [a for a in _ACRONYM_RE.findall(spoken) if a not in {"OK", "AI", "US", "UK", "EU", "PM", "AM"}]
    acr_counts = Counter(acronyms)
    fillers = [f.strip().lower() for f in _FILLER_RE.findall(spoken)]
    filler_counts = Counter(fillers)
    custom_hits: dict[str, int] = {}
    low = spoken.lower()
    for term in (jargon_terms or []):
        t = str(term).strip()
        if t:
            cnt = low.count(t.lower())
            if cnt > 0:
                custom_hits[t] = cnt

    jargon_total = sum(acr_counts.values()) + sum(custom_hits.values())
    jargon_pct = round((jargon_total / max(1.0, eq_total)) * 100.0, 2)
    filler_pct = round((sum(filler_counts.values()) / max(1.0, eq_total)) * 100.0, 2)
    return {
        "equiv_words": round(eq_total, 1),
        "acronym_counts": dict(acr_counts.most_common(10)),
        "custom_jargon_counts": custom_hits,
        "jargon_density_pct": jargon_pct,
        "filler_counts": dict(filler_counts.most_common(10)),
        "filler_density_pct": filler_pct,
        "clarity_status": "clean" if (jargon_pct <= 6.0 and filler_pct <= 3.0) else "review_wording",
    }


def check_visual_callout_cadence(
    script: str,
    target_max_gap_sec: float = 45.0,
    words_per_min: float = 145.0,
) -> dict[str, Any]:
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    matches = list(_VISUAL_CUE_RE.finditer(script))
    total_dur = estimate_script_duration(script, words_per_min=words_per_min)["duration_sec"]
    if not matches:
        return {
            "cue_count": 0,
            "total_duration_sec": total_dur,
            "max_gap_sec": total_dur,
            "long_gap_count": 1 if total_dur > target_max_gap_sec else 0,
            "cadence_status": "missing_cues" if total_dur > target_max_gap_sec else "short_script",
            "gaps_sec": [total_dur],
        }

    gaps: list[float] = []
    prev_end = 0
    for m in matches:
        seg = script[prev_end : m.start()]
        if seg.strip():
            gaps.append(estimate_script_duration(seg, words_per_min=words_per_min)["duration_sec"])
        prev_end = m.end()
    tail = script[prev_end:]
    if tail.strip():
        gaps.append(estimate_script_duration(tail, words_per_min=words_per_min)["duration_sec"])

    max_gap = round(max(gaps, default=0.0), 1)
    long_gaps = sum(1 for g in gaps if g > target_max_gap_sec)
    return {
        "cue_count": len(matches),
        "total_duration_sec": total_dur,
        "max_gap_sec": max_gap,
        "long_gap_count": long_gaps,
        "cadence_status": "balanced" if long_gaps == 0 else "static_stretch",
        "gaps_sec": [round(g, 1) for g in gaps],
    }


def render_script_lint_report(
    script: str,
    words_per_min: float = 145.0,
    target_max_gap_sec: float = 45.0,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    dur = estimate_script_duration(script, words_per_min=words_per_min)
    breath = flag_long_breath_sentences(script)
    jf = audit_jargon_and_fillers(script)
    cad = check_visual_callout_cadence(script, target_max_gap_sec=target_max_gap_sec, words_per_min=words_per_min)
    payload = {"duration": dur, "breath": breath, "jargon_and_fillers": jf, "visual_cadence": cad}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Voice Script Lint Report",
        "",
        f"- **Estimated Runtime**: {dur['formatted_duration']} ({dur['duration_sec']}s, {dur['word_count']} EN words, {dur['cjk_char_count']} CJK chars)",
        f"- **Breath Sentences**: {breath['flagged_count']}/{breath['sentence_count']} over limit",
        f"- **Jargon / Filler**: {jf['jargon_density_pct']}% jargon, {jf['filler_density_pct']}% fillers (`{jf['clarity_status']}`)",
        f"- **Visual Cadence**: {cad['cue_count']} cues, max gap {cad['max_gap_sec']}s (`{cad['cadence_status']}`)",
    ]
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "estimate_script_duration":
            res = estimate_script_duration(params.get("script", ""), float(params.get("words_per_min", 145.0)), float(params.get("cjk_chars_per_min", 210.0)))
        elif name == "flag_long_breath_sentences":
            res = flag_long_breath_sentences(params.get("script", ""), int(params.get("max_words", 26)))
        elif name == "audit_jargon_and_fillers":
            res = audit_jargon_and_fillers(params.get("script", ""), params.get("jargon_terms"))
        elif name == "check_visual_callout_cadence":
            res = check_visual_callout_cadence(params.get("script", ""), float(params.get("target_max_gap_sec", 45.0)), float(params.get("words_per_min", 145.0)))
        elif name == "render_script_lint_report":
            res = render_script_lint_report(params.get("script", ""), float(params.get("words_per_min", 145.0)), float(params.get("target_max_gap_sec", 45.0)), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Voice Script Lint CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
