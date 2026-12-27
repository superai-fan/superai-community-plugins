"""Pure-stdlib bilingual EN/ZH conversation readability and cognitive-load analyzer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-conv-read-level"

_SENT_RE = re.compile(r"[.!?。！？]+")
_CLAUSE_RE = re.compile(r"[,;:，；：—()（）]+")
_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_ACRONYM_RE = re.compile(r"\b[A-Z]{2,6}s?\b")
_PASSIVE_RE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+[a-z]{3,}(?:ed|en|wn|tn)\b", re.IGNORECASE)
_STOP_ACR = {"OK", "AM", "PM", "US", "UK", "ID", "VS", "OR", "AND", "NOT", "FOR", "THE"}

_PLAIN_SWAPS: tuple[tuple[str, str], ...] = (
    ("in order to", "to"),
    ("due to the fact that", "because"),
    ("at this point in time", "now"),
    ("prior to", "before"),
    ("subsequent to", "after"),
    ("commence", "start"),
    ("terminate", "end"),
    ("utilize", "use"),
    ("leverage", "use"),
    ("facilitate", "help"),
    ("demonstrate", "show"),
    ("approximately", "about"),
    ("synergy", "teamwork"),
    ("as soon as possible", "soon"),
    ("with respect to", "about"),
    ("赋能", "支持"),
    ("抓手", "关键做法"),
    ("颗粒度", "细度"),
    ("拉通", "协同"),
    ("进行优化", "优化"),
)
_JARGON_LIST = (
    "synergy", "leverage", "utilize", "paradigm", "holistic", "bandwidth", "circle back",
    "actionable", "granular", "ideate", "boil the ocean", "deep dive",
    "赋能", "抓手", "闭环", "拉通", "对齐", "沉淀", "颗粒度", "打法",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_readability",
        "description": "Measure EN/ZH sentence/clause length, passive/jargon/acronym density, grade, and cognitive load.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "suggest_plain_rewrites",
        "description": "Suggest plain-language EN/ZH phrase replacements and preview readability lift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compare_turn_readability",
        "description": "Compare readability and cognitive load across multiple turns or revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "flag_dense_sentences",
        "description": "Flag sentences exceeding length or clause-count thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "max_words": {"type": "integer"},
                "max_clauses": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "render_readability_report",
        "description": "Render an analyze_readability result as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "analysis": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["analysis"],
        },
    },
]


def _syllables(word: str) -> int:
    clean = re.sub(r"[^a-z]", "", word.lower())
    if not clean:
        return 0
    if len(clean) <= 3:
        return 1
    groups = re.findall(r"[aeiouy]+", clean)
    count = len(groups)
    if clean.endswith("e") and count > 1:
        count -= 1
    return max(1, count)


def _units(text: str) -> int:
    return len(_WORD_RE.findall(text)) + round(len(_CJK_RE.findall(text)) / 2)


def analyze_readability(text: str) -> dict[str, Any]:
    """Analyze bilingual EN/ZH readability metrics, reading grade, and cognitive load."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    raw = text.strip()
    low = raw.lower()
    words = _WORD_RE.findall(raw)
    cjk_chars = len(_CJK_RE.findall(raw))
    total_units = max(1, len(words) + round(cjk_chars / 2))

    sentences = [s.strip() for s in _SENT_RE.split(raw) if s.strip()]
    sent_count = max(1, len(sentences))
    clauses = [c.strip() for c in _CLAUSE_RE.split(raw) if c.strip()]
    clauses_per_sent = round(len(clauses) / sent_count, 2)
    avg_sent_units = round(total_units / sent_count, 1)

    passives = _PASSIVE_RE.findall(raw)
    jargon_hits = [j for j in _JARGON_LIST if (j in raw if _CJK_RE.search(j) else re.search(r"(?<!\w)" + re.escape(j) + r"(?!\w)", low))]
    acronyms = [a for a in _ACRONYM_RE.findall(raw) if a.rstrip("s") not in _STOP_ACR]

    passive_density = round((len(passives) / sent_count) * 100.0, 1)
    jargon_density = round((len(jargon_hits) / total_units) * 100.0, 2)
    acronym_density = round((len(acronyms) / total_units) * 100.0, 2)

    if words:
        syl_total = sum(_syllables(w) for w in words)
        wps = len(words) / sent_count
        spw = syl_total / len(words)
        ease = round(max(0.0, min(100.0, 206.835 - 1.015 * wps - 84.6 * spw)), 1)
        grade = round(max(1.0, min(18.0, 0.39 * wps + 11.8 * spw - 15.59)), 1)
    else:
        cjk_per_sent = cjk_chars / sent_count
        ease = round(max(0.0, min(100.0, 100.0 - max(0.0, cjk_per_sent - 16.0) * 1.8 - len(jargon_hits) * 8.0)), 1)
        grade = round(max(1.0, min(16.0, 4.0 + cjk_per_sent / 8.0)), 1)

    load_raw = (
        max(0.0, avg_sent_units - 14.0) * 2.2
        + max(0.0, clauses_per_sent - 2.0) * 12.0
        + len(passives) * 7.0
        + len(jargon_hits) * 8.0
        + len(acronyms) * 3.0
    )
    cognitive_score = round(min(100.0, load_raw), 1)
    load_level = "high" if cognitive_score >= 55 else "medium" if cognitive_score >= 25 else "low"
    lang = "mixed" if (words and cjk_chars) else ("zh" if cjk_chars > 0 else "en")

    return {
        "language": lang,
        "unit_count": total_units,
        "sentence_count": sent_count,
        "avg_sentence_units": avg_sent_units,
        "clauses_per_sentence": clauses_per_sent,
        "reading_ease": ease,
        "reading_grade": grade,
        "passive_count": len(passives),
        "passive_density_pct": passive_density,
        "jargon_hits": jargon_hits,
        "jargon_density_pct": jargon_density,
        "acronyms": sorted(set(acronyms)),
        "acronym_density_pct": acronym_density,
        "cognitive_load_score": cognitive_score,
        "cognitive_load_level": load_level,
    }


def suggest_plain_rewrites(text: str) -> dict[str, Any]:
    """Apply plain-language substitutions and return before/after readability deltas."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    before = analyze_readability(text)
    updated = text
    swaps: list[dict[str, str]] = []

    for src, dst in _PLAIN_SWAPS:
        if _CJK_RE.search(src):
            if src in updated:
                updated = updated.replace(src, dst)
                swaps.append({"from": src, "to": dst})
        else:
            pat = re.compile(r"(?<!\w)" + re.escape(src) + r"(?!\w)", re.IGNORECASE)
            if pat.search(updated):
                updated = pat.sub(dst, updated)
                swaps.append({"from": src, "to": dst})

    updated = re.sub(r"[ \t]{2,}", " ", updated).strip()
    after = analyze_readability(updated)
    return {
        "swap_count": len(swaps),
        "swaps": swaps,
        "rewritten": updated,
        "ease_before": before["reading_ease"],
        "ease_after": after["reading_ease"],
        "ease_delta": round(after["reading_ease"] - before["reading_ease"], 1),
        "load_delta": round(after["cognitive_load_score"] - before["cognitive_load_score"], 1),
    }


def compare_turn_readability(turns: list[str]) -> dict[str, Any]:
    """Compare readability scores across multiple conversation turns."""
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list of strings")
    per_turn = [
        {"index": idx, **analyze_readability(str(t))}
        for idx, t in enumerate(turns)
        if str(t).strip()
    ]
    if not per_turn:
        raise ValueError("turns contained no non-empty strings")
    easiest = max(per_turn, key=lambda x: x["reading_ease"])
    densest = max(per_turn, key=lambda x: x["cognitive_load_score"])
    avg_ease = round(sum(t["reading_ease"] for t in per_turn) / len(per_turn), 1)
    return {
        "turn_count": len(per_turn),
        "avg_reading_ease": avg_ease,
        "easiest_turn_index": easiest["index"],
        "densest_turn_index": densest["index"],
        "turns": per_turn,
    }


def flag_dense_sentences(
    text: str,
    max_words: int = 24,
    max_clauses: int = 3,
) -> dict[str, Any]:
    """Identify sentences exceeding length or clause-count thresholds."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    if max_words < 5 or max_clauses < 1:
        raise ValueError("max_words must be >= 5 and max_clauses >= 1")
    flagged: list[dict[str, Any]] = []
    sentences = [s.strip() for s in _SENT_RE.split(text.strip()) if s.strip()]
    for idx, sent in enumerate(sentences, start=1):
        units = _units(sent)
        clause_n = len([c for c in _CLAUSE_RE.split(sent) if c.strip()])
        reasons: list[str] = []
        if units > max_words:
            reasons.append(f"length:{units}>{max_words}")
        if clause_n > max_clauses:
            reasons.append(f"clauses:{clause_n}>{max_clauses}")
        if reasons:
            flagged.append({"sentence_index": idx, "units": units, "clauses": clause_n, "reasons": reasons, "text": sent[:160]})
    return {
        "sentence_count": len(sentences),
        "flagged_count": len(flagged),
        "sentences": flagged,
    }


def render_readability_report(
    analysis: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Readability & Cognitive Load Report",
) -> dict[str, Any]:
    """Render an analyze_readability result as Markdown or JSON."""
    if not isinstance(analysis, dict):
        raise ValueError("analysis must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **analysis}, ensure_ascii=False, indent=2)}

    lines = [
        f"# {title}",
        f"- **Reading Ease**: {analysis.get('reading_ease', 0)}/100 | **Grade**: {analysis.get('reading_grade', 0)} | **Cognitive Load**: `{analysis.get('cognitive_load_level', 'low')}` ({analysis.get('cognitive_load_score', 0)})",
        f"- **Avg Sentence Length**: {analysis.get('avg_sentence_units', 0)} | **Clauses/Sent**: {analysis.get('clauses_per_sentence', 0)} | **Passive**: {analysis.get('passive_count', 0)}",
        f"- **Jargon**: {', '.join(analysis.get('jargon_hits', [])) or 'none'} | **Acronyms**: {', '.join(analysis.get('acronyms', [])) or 'none'}",
    ]
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "analyze_readability":
            result = analyze_readability(payload["text"])
        elif name == "suggest_plain_rewrites":
            result = suggest_plain_rewrites(payload["text"])
        elif name == "compare_turn_readability":
            result = compare_turn_readability(payload["turns"])
        elif name == "flag_dense_sentences":
            result = flag_dense_sentences(
                payload["text"],
                int(payload.get("max_words", 24)),
                int(payload.get("max_clauses", 3)),
            )
        elif name == "render_readability_report":
            result = render_readability_report(
                payload["analysis"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Readability & Cognitive Load Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bilingual conversation readability and cognitive-load analyzer")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
