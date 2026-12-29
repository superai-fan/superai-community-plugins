"""Narration Script Breath, Pause & Stress Map using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-voice-breath-guide"

BREAK_CONJUNCTIONS = {"however", "because", "although", "therefore", "whereas", "while", "before", "after", "which", "unless"}

STRESS_HINTS = {
    "always", "never", "first", "second", "third", "only", "must", "critical",
    "key", "best", "worst", "every", "zero", "free", "new", "proven", "faster",
    "核心", "关键", "务必", "绝对", "必须", "第一", "第二", "最后", "唯一", "显著",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "annotate_breath_marks",
        "description": "Insert short catch-breath (/) and full-reset (//) markers into a narration script.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
                "catch_breath_sec": {"type": "number", "default": 4.2},
            },
            "required": ["script"],
        },
    },
    {
        "name": "detect_tongue_twisters",
        "description": "Detect rapid alliteration, sibilant bursts, and repeated tricky syllables in narration text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "min_run": {"type": "integer", "default": 3},
            },
            "required": ["script"],
        },
    },
    {
        "name": "audit_vocal_stamina",
        "description": "Audit single-breath clause lengths and consecutive dense spans for vocal fatigue risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
                "max_single_breath_sec": {"type": "number", "default": 8.5},
            },
            "required": ["script"],
        },
    },
    {
        "name": "build_narration_guide",
        "description": "Compile a Markdown rehearsal guide with breath marks, stress cues, twister alerts, and stamina score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "title": {"type": "string", "default": "Narration Rehearsal Guide"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
            },
            "required": ["script"],
        },
    },
]


def _count_units(text: str) -> tuple[int, int]:
    en_w = len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return en_w, cjk


def _est_sec(text: str, en_wpm: float, zh_cpm: float) -> float:
    en_w, cjk = _count_units(text)
    return (en_w / (en_wpm / 60.0)) + (cjk / (zh_cpm / 60.0))


def _initial_sound(word: str) -> str:
    low = word.lower()
    for dig in ("sh", "ch", "th", "ph", "wh"):
        if low.startswith(dig):
            return dig
    return low[0] if low else ""


def annotate_breath_marks(
    script: str,
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
    catch_breath_sec: float = 4.2,
) -> dict[str, Any]:
    """Insert ergonomic / (catch breath) and // (full reset) marks into a script."""
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    if en_wpm <= 0 or zh_cpm <= 0:
        raise ValueError("en_wpm and zh_cpm must be positive.")

    short_marks = 0
    full_marks = 0
    out_paragraphs: list[str] = []

    for para in re.split(r"\n\s*\n+", script.strip()):
        flat = re.sub(r"\s+", " ", para.strip())
        sentences = re.split(r"(?<=[.!?。！？])\s*", flat)
        annotated_sents: list[str] = []
        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            clauses = re.split(r"(?<=[,;:，；：—])\s*", sent)
            built_clauses: list[str] = []
            for idx, clause in enumerate(clauses):
                c_text = clause.strip()
                if not c_text:
                    continue
                if _est_sec(c_text, en_wpm, zh_cpm) > catch_breath_sec and " " in c_text:
                    words = c_text.split(" ")
                    acc_words: list[str] = []
                    for w_idx, w in enumerate(words):
                        acc_words.append(w)
                        clean_next = re.sub(r"[^a-zA-Z]", "", words[w_idx + 1]).lower() if w_idx + 1 < len(words) else ""
                        if (
                            w_idx + 1 < len(words)
                            and (
                                _est_sec(" ".join(acc_words), en_wpm, zh_cpm) >= catch_breath_sec
                                or (clean_next in BREAK_CONJUNCTIONS and _est_sec(" ".join(acc_words), en_wpm, zh_cpm) >= 2.2)
                            )
                        ):
                            acc_words.append("/")
                            short_marks += 1
                            built_clauses.append(" ".join(acc_words))
                            acc_words = []
                    if acc_words:
                        built_clauses.append(" ".join(acc_words))
                else:
                    built_clauses.append(c_text)
                if idx < len(clauses) - 1:
                    built_clauses.append("/")
                    short_marks += 1
            annotated_sents.append(" ".join(built_clauses) + " //")
            full_marks += 1
        out_paragraphs.append(" ".join(annotated_sents))

    annotated = "\n\n".join(out_paragraphs)
    annotated = re.sub(r"\s+/\s+/\s+", " / ", annotated)
    annotated = re.sub(r"\s+/\s+//", " //", annotated)
    return {
        "short_breath_count": short_marks,
        "full_reset_count": full_marks,
        "estimated_duration_sec": round(_est_sec(script, en_wpm, zh_cpm) + short_marks * 0.28 + full_marks * 0.65, 2),
        "annotated_script": annotated,
    }


def detect_tongue_twisters(script: str, min_run: int = 3) -> dict[str, Any]:
    """Detect rapid alliteration, sibilant clusters, and repeated CJK sound traps."""
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    alerts: list[dict[str, Any]] = []

    words = re.findall(r"[A-Za-z']+", script)
    i = 0
    while i < len(words):
        init = _initial_sound(words[i])
        j = i + 1
        while j < len(words) and _initial_sound(words[j]) == init:
            j += 1
        run_len = j - i
        if run_len >= max(3, int(min_run)) and init:
            alerts.append(
                {
                    "kind": "alliteration_run",
                    "sound": init,
                    "length": run_len,
                    "snippet": " ".join(words[i:j]),
                }
            )
        i = j

    # Sibilant density inside sliding 8-word windows
    sibilant_sounds = {"s", "sh", "ch", "z"}
    for idx in range(0, max(0, len(words) - 5)):
        window = words[idx : idx + 6]
        sib_hits = sum(1 for w in window if _initial_sound(w) in sibilant_sounds or w.lower().count("s") >= 2)
        if sib_hits >= 4:
            snippet = " ".join(window)
            if not any(a["kind"] == "sibilant_cluster" and snippet[:12] in a["snippet"] for a in alerts):
                alerts.append({"kind": "sibilant_cluster", "sound": "s/sh/ch", "length": sib_hits, "snippet": snippet})

    # CJK tongue-twister patterns (4+ chars where 2+ repeat or mirror closely)
    for clause in re.findall(r"[\u4e00-\u9fff]{5,}", script):
        unique_ratio = len(set(clause)) / len(clause)
        if unique_ratio <= 0.65:
            alerts.append({"kind": "cjk_repetition", "sound": "repeat", "length": len(clause), "snippet": clause[:24]})

    return {
        "alert_count": len(alerts),
        "alerts": alerts,
    }


def audit_vocal_stamina(
    script: str,
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
    max_single_breath_sec: float = 8.5,
) -> dict[str, Any]:
    """Audit clause durations against single-breath stamina limits."""
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    clauses = [c.strip() for c in re.split(r"[,.;:!?，。；：！？]+", script) if c.strip()]
    long_spans: list[dict[str, Any]] = []
    durations: list[float] = []

    for idx, cl in enumerate(clauses, start=1):
        dur = _est_sec(cl, en_wpm, zh_cpm)
        durations.append(dur)
        if dur > max_single_breath_sec:
            long_spans.append(
                {
                    "clause": idx,
                    "est_sec": round(dur, 2),
                    "snippet": cl[:52],
                }
            )

    max_dur = max(durations) if durations else 0.0
    score = max(0, min(100, int(round(100 - len(long_spans) * 14 - max(0.0, max_dur - max_single_breath_sec) * 6))))
    return {
        "clause_count": len(clauses),
        "max_clause_sec": round(max_dur, 2),
        "avg_clause_sec": round(sum(durations) / max(1, len(durations)), 2),
        "over_limit_count": len(long_spans),
        "stamina_score": score,
        "passed": len(long_spans) == 0,
        "long_spans": long_spans,
    }


def _highlight_stress(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        w = match.group(0)
        if w.lower() in STRESS_HINTS:
            return f"**{w}**"
        return w

    out = re.sub(r"\b[A-Za-z]+\b", repl, text)
    for zh_word in STRESS_HINTS:
        if re.search(r"[\u4e00-\u9fff]", zh_word) and zh_word in out:
            out = out.replace(zh_word, f"**{zh_word}**")
    return out


def build_narration_guide(
    script: str,
    title: str = "Narration Rehearsal Guide",
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
) -> dict[str, Any]:
    """Build a complete Markdown rehearsal guide with breath, stress, and twister notes."""
    breaths = annotate_breath_marks(script, en_wpm=en_wpm, zh_cpm=zh_cpm)
    twisters = detect_tongue_twisters(script)
    stamina = audit_vocal_stamina(script, en_wpm=en_wpm, zh_cpm=zh_cpm)
    stressed = _highlight_stress(breaths["annotated_script"])

    lines = [
        f"# {title}",
        "",
        f"- Estimated Runtime: **{breaths['estimated_duration_sec']}s**",
        f"- Catch Breaths (`/`): **{breaths['short_breath_count']}** | Resets (`//`): **{breaths['full_reset_count']}**",
        f"- Vocal Stamina Score: **{stamina['stamina_score']}/100**",
        "",
        "## Annotated Script",
        "",
        stressed,
        "",
    ]
    if twisters["alerts"]:
        lines.append("## Tongue-Twister Alerts")
        for a in twisters["alerts"]:
            lines.append(f"- `{a['kind']}` ({a['sound']}): {a['snippet']}")
        lines.append("")
    if stamina["long_spans"]:
        lines.append("## Long Single-Breath Clauses")
        for sp in stamina["long_spans"]:
            lines.append(f"- Clause #{sp['clause']} (~{sp['est_sec']}s): {sp['snippet']}")
        lines.append("")

    return {
        "stamina_score": stamina["stamina_score"],
        "twister_alert_count": twisters["alert_count"],
        "estimated_duration_sec": breaths["estimated_duration_sec"],
        "markdown": "\n".join(lines).strip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for voice-breath-guide."""
    args = arguments or {}
    if name == "annotate_breath_marks":
        return annotate_breath_marks(**args)
    if name == "detect_tongue_twisters":
        return detect_tongue_twisters(**args)
    if name == "audit_vocal_stamina":
        return audit_vocal_stamina(**args)
    if name == "build_narration_guide":
        return build_narration_guide(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Narration Script Breath, Pause & Stress Map CLI")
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
