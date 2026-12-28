"""Speech Script Pace — bilingual voice-over pacing analyzer & teleprompter chunker.

Pure Python 3.12 stdlib only. Zero external dependencies.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
import unicodedata

PLUGIN_ID = "superai-speech-script-pace"

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
EN_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)*")
EXPLICIT_PAUSE_RE = re.compile(r"\[pause(?::(\d+(?:\.\d+)?)s?)?\]", re.IGNORECASE)
SENT_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s*")
CLAUSE_SPLIT_RE = re.compile(r"([,;:\u3001，；：.!?。！？])")

CURRENCY_RE = re.compile(r"[$€£¥￥]\s?\d[\d,]*(?:\.\d+)?")
PERCENT_RE = re.compile(r"\b\d+(?:\.\d+)?%")
DATE_RE = re.compile(r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b")
LARGE_NUM_RE = re.compile(r"\b\d{1,3}(?:,\d{3})+\b|\b\d{4,}\b")
ABBREV_RE = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|vs|etc|e\.g|i\.e|approx)\.")
ZH_TWISTER_SETS = (
    ("十", "四"),
    ("吃", "次"),
    ("是", "事"),
    ("师", "狮"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_pacing",
        "description": "Estimate bilingual speaking duration from English WPM, Chinese CPM, punctuation pauses, and explicit [pause:Xs] tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "en_wpm": {"type": "number", "description": "English words per minute (default 150)."},
                "zh_cpm": {"type": "number", "description": "CJK characters per minute (default 240)."},
                "target_seconds": {"type": "number", "description": "Optional target runtime to evaluate fit."},
            },
            "required": ["script"],
        },
    },
    {
        "name": "inject_breath_markers",
        "description": "Insert [breath] and [pause] cues at natural clause boundaries for easier voice-over delivery.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "max_words_per_breath": {"type": "integer", "description": "Max English words before a breath marker (default 18)."},
                "max_cjk_per_breath": {"type": "integer", "description": "Max CJK characters before a breath marker (default 24)."},
            },
            "required": ["script"],
        },
    },
    {
        "name": "lint_script",
        "description": "Audit script for unexpanded numbers/currencies/dates/abbreviations, long breathless sentences, and tongue-twister patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "max_sentence_words": {"type": "integer", "description": "Warning threshold for English sentence length (default 28)."},
                "max_sentence_cjk": {"type": "integer", "description": "Warning threshold for Chinese sentence length (default 45)."},
            },
            "required": ["script"],
        },
    },
    {
        "name": "chunk_teleprompter",
        "description": "Split a script into readable teleprompter cards with display-width limits and cumulative timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "max_chars_per_line": {"type": "integer", "description": "Display width per line (default 36)."},
                "max_lines_per_card": {"type": "integer", "description": "Lines per card (default 3)."},
                "en_wpm": {"type": "number"},
                "zh_cpm": {"type": "number"},
            },
            "required": ["script"],
        },
    },
]


def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _strip_stage_tags(text: str) -> str:
    return re.sub(r"\[(?:breath|pause(?::\d+(?:\.\d+)?s?)?)\]", " ", text, flags=re.IGNORECASE)


def estimate_pacing(
    script: str,
    en_wpm: float = 150.0,
    zh_cpm: float = 240.0,
    target_seconds: float | None = None,
) -> dict[str, Any]:
    if en_wpm <= 0 or zh_cpm <= 0:
        raise ValueError("en_wpm and zh_cpm must be greater than 0")
    explicit_pause_s = sum(float(m.group(1)) if m.group(1) else 0.5 for m in EXPLICIT_PAUSE_RE.finditer(script))
    clean = _strip_stage_tags(script)
    cjk_chars = len(CJK_RE.findall(clean))
    non_cjk = CJK_RE.sub(" ", clean)
    en_words = len(EN_WORD_RE.findall(non_cjk))

    comma_count = len(re.findall(r"[,;:\u3001，；：]", clean))
    sent_count = len(re.findall(r"[.!?。！？]", clean))
    para_breaks = max(0, len([p for p in re.split(r"\n{2,}", clean.strip()) if p.strip()]) - 1) if clean.strip() else 0

    speech_s = (en_words / en_wpm) * 60.0 + (cjk_chars / zh_cpm) * 60.0
    pause_s = comma_count * 0.25 + sent_count * 0.55 + para_breaks * 0.9 + explicit_pause_s
    total_s = round(speech_s + pause_s, 2)

    mins, secs = divmod(int(round(total_s)), 60)
    result: dict[str, Any] = {
        "en_words": en_words,
        "cjk_chars": cjk_chars,
        "comma_pauses": comma_count,
        "sentence_pauses": sent_count,
        "paragraph_breaks": para_breaks,
        "explicit_pause_s": round(explicit_pause_s, 2),
        "speech_seconds": round(speech_s, 2),
        "pause_seconds": round(pause_s, 2),
        "estimated_seconds": total_s,
        "formatted_duration": f"{mins:02d}:{secs:02d}",
        "en_wpm": float(en_wpm),
        "zh_cpm": float(zh_cpm),
    }
    if target_seconds is not None:
        if target_seconds <= 0:
            raise ValueError("target_seconds must be greater than 0")
        delta = round(total_s - float(target_seconds), 2)
        if abs(delta) <= max(2.0, float(target_seconds) * 0.08):
            fit = "on_target"
        elif delta > 0:
            fit = "too_long"
        else:
            fit = "too_short"
        result["target_seconds"] = float(target_seconds)
        result["delta_seconds"] = delta
        result["fit_status"] = fit
    return result


def inject_breath_markers(
    script: str,
    max_words_per_breath: int = 18,
    max_cjk_per_breath: int = 24,
) -> dict[str, Any]:
    if max_words_per_breath < 4 or max_cjk_per_breath < 6:
        raise ValueError("Breath limits are too small")
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", script.strip()) if p.strip()]
    out_paras: list[str] = []
    breath_count = 0
    pause_count = 0

    for p_idx, para in enumerate(paragraphs):
        parts = CLAUSE_SPLIT_RE.split(para)
        buf = ""
        words_since = 0
        cjk_since = 0
        for i in range(0, len(parts), 2):
            seg = parts[i]
            punct = parts[i + 1] if i + 1 < len(parts) else ""
            if not seg.strip() and not punct:
                continue
            piece = seg + punct
            buf += piece
            cjk_since += len(CJK_RE.findall(seg))
            words_since += len(EN_WORD_RE.findall(CJK_RE.sub(" ", seg)))
            is_end = punct in ".!?。！？"
            is_clause = punct in ",;:\u3001，；："
            if is_end and (words_since >= 6 or cjk_since >= 10):
                buf += " [pause:0.5s]"
                pause_count += 1
                words_since = 0
                cjk_since = 0
            elif is_clause and (words_since >= max_words_per_breath or cjk_since >= max_cjk_per_breath):
                buf += " [breath]"
                breath_count += 1
                words_since = 0
                cjk_since = 0
        out_paras.append(re.sub(r"[ \t]{2,}", " ", buf).strip())
        if p_idx < len(paragraphs) - 1:
            pause_count += 1

    annotated = "\n\n[pause:0.8s]\n\n".join(out_paras)
    return {
        "breath_markers": breath_count,
        "pause_markers": pause_count,
        "annotated_script": annotated,
    }


def _suggest_expansion(token: str) -> str:
    if token.endswith("%"):
        return f"Say '{token[:-1]} percent' / 读作“百分之{token[:-1]}”"
    if token[0] in "$€£¥￥":
        symbol_map = {"$": "dollars", "€": "euros", "£": "pounds", "¥": "yuan", "￥": "yuan"}
        return f"Expand currency verbally (e.g. {token[1:]} {symbol_map[token[0]]})"
    if re.match(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", token):
        return f"Spell out date verbally instead of '{token}'"
    return f"Consider spelling out '{token}' for natural speech"


def lint_script(
    script: str,
    max_sentence_words: int = 28,
    max_sentence_cjk: int = 45,
) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    for label, pattern in (
        ("currency", CURRENCY_RE),
        ("percent", PERCENT_RE),
        ("date", DATE_RE),
        ("large_number", LARGE_NUM_RE),
        ("abbreviation", ABBREV_RE),
    ):
        for m in pattern.finditer(script):
            tok = m.group(0)
            findings.append({
                "rule": f"expand_{label}",
                "severity": "info" if label == "abbreviation" else "warning",
                "match": tok,
                "suggestion": _suggest_expansion(tok),
            })

    # Sentence length checks
    for sent in [s.strip() for s in SENT_SPLIT_RE.split(script) if s.strip()]:
        cjk_n = len(CJK_RE.findall(sent))
        en_n = len(EN_WORD_RE.findall(CJK_RE.sub(" ", sent)))
        if en_n > max_sentence_words or cjk_n > max_sentence_cjk:
            findings.append({
                "rule": "long_sentence",
                "severity": "warning",
                "match": sent[:60] + ("..." if len(sent) > 60 else ""),
                "suggestion": "Split sentence or add a breath marker to keep delivery steady.",
            })
        # English alliteration / tongue-twister run (3+ consecutive same starting consonant)
        words = [w.lower() for w in re.findall(r"[A-Za-z]+", sent)]
        run = 1
        for idx in range(1, len(words)):
            if len(words[idx]) >= 3 and words[idx][0] == words[idx - 1][0] and words[idx][0] not in "aeiou":
                run += 1
                if run == 4:
                    findings.append({
                        "rule": "tongue_twister_alliteration",
                        "severity": "warning",
                        "match": " ".join(words[idx - 3 : idx + 1]),
                        "suggestion": "Four consecutive words share the same starting consonant; verify ease of pronunciation.",
                    })
            else:
                run = 1
        # Chinese confusable character pair density
        for a, b in ZH_TWISTER_SETS:
            if sent.count(a) >= 2 and sent.count(b) >= 2:
                findings.append({
                    "rule": "zh_tongue_twister",
                    "severity": "warning",
                    "match": f"{a}/{b} in: {sent[:40]}",
                    "suggestion": f"Frequent alternation of '{a}' and '{b}' may cause slurring.",
                })

    score = max(0, 100 - sum(8 if f["severity"] == "warning" else 3 for f in findings))
    return {
        "issue_count": len(findings),
        "readiness_score": score,
        "findings": findings,
    }


def chunk_teleprompter(
    script: str,
    max_chars_per_line: int = 36,
    max_lines_per_card: int = 3,
    en_wpm: float = 150.0,
    zh_cpm: float = 240.0,
) -> dict[str, Any]:
    if max_chars_per_line < 10 or max_lines_per_card < 1:
        raise ValueError("max_chars_per_line must be >= 10 and max_lines_per_card >= 1")
    clean = re.sub(r"\s+", " ", script.strip())
    if not clean:
        return {"card_count": 0, "total_seconds": 0.0, "cards": []}

    has_cjk = bool(CJK_RE.search(clean))
    lines: list[str] = []
    if has_cjk:
        cur = ""
        cur_w = 0
        for ch in clean:
            cw = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
            if cur and cur_w + cw > max_chars_per_line:
                lines.append(cur.strip())
                cur = ch.lstrip()
                cur_w = _display_width(cur)
            else:
                cur += ch
                cur_w += cw
        if cur.strip():
            lines.append(cur.strip())
    else:
        cur = ""
        for w in clean.split(" "):
            cand = f"{cur} {w}".strip()
            if _display_width(cand) <= max_chars_per_line or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)

    cards: list[dict[str, Any]] = []
    t = 0.0
    for idx in range(0, len(lines), max_lines_per_card):
        group = lines[idx : idx + max_lines_per_card]
        text = "\n".join(group)
        est = estimate_pacing(text, en_wpm=en_wpm, zh_cpm=zh_cpm)
        dur = max(1.0, float(est["estimated_seconds"]))
        cards.append({
            "card": len(cards) + 1,
            "start_s": round(t, 2),
            "end_s": round(t + dur, 2),
            "duration_s": round(dur, 2),
            "text": text,
        })
        t += dur
    return {"card_count": len(cards), "total_seconds": round(t, 2), "cards": cards}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "estimate_pacing":
            return {
                "ok": True,
                "result": estimate_pacing(
                    script=str(args.get("script", "")),
                    en_wpm=float(args.get("en_wpm", 150.0)),
                    zh_cpm=float(args.get("zh_cpm", 240.0)),
                    target_seconds=float(args["target_seconds"]) if args.get("target_seconds") is not None else None,
                ),
            }
        if tool_name == "inject_breath_markers":
            return {
                "ok": True,
                "result": inject_breath_markers(
                    script=str(args.get("script", "")),
                    max_words_per_breath=int(args.get("max_words_per_breath", 18)),
                    max_cjk_per_breath=int(args.get("max_cjk_per_breath", 24)),
                ),
            }
        if tool_name == "lint_script":
            return {
                "ok": True,
                "result": lint_script(
                    script=str(args.get("script", "")),
                    max_sentence_words=int(args.get("max_sentence_words", 28)),
                    max_sentence_cjk=int(args.get("max_sentence_cjk", 45)),
                ),
            }
        if tool_name == "chunk_teleprompter":
            return {
                "ok": True,
                "result": chunk_teleprompter(
                    script=str(args.get("script", "")),
                    max_chars_per_line=int(args.get("max_chars_per_line", 36)),
                    max_lines_per_card=int(args.get("max_lines_per_card", 3)),
                    en_wpm=float(args.get("en_wpm", 150.0)),
                    zh_cpm=float(args.get("zh_cpm", 240.0)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Speech Script Pace CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}))
        return 1
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
