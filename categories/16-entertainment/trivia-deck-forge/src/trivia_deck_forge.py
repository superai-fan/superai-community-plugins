"""Pure-Python flashcard/trivia deck auditor, SM-2 & Leitner scheduler, and zero-CDN quiz sheet exporter."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import random
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-trivia-deck-forge"

DEFAULT_LEITNER_DAYS = [1, 2, 4, 8, 16]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_trivia_deck",
        "description": "Validate MCQ, cloze, and QA flashcard decks for duplicates, invalid keys, and distractor bias.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cards": {"type": "array", "items": {"type": "object"}, "description": "List of card dicts."},
            },
            "required": ["cards"],
        },
    },
    {
        "name": "schedule_sm2_review",
        "description": "Update a flashcard's interval, repetitions, ease factor, and due date using the SM-2 algorithm.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "quality": {"type": "integer", "description": "Recall quality 0..5."},
                "repetitions": {"type": "integer", "description": "Previous consecutive successful reviews (default 0)."},
                "interval_days": {"type": "integer", "description": "Previous interval in days (default 0)."},
                "ease_factor": {"type": "number", "description": "Previous ease factor (default 2.5)."},
                "review_date": {"type": "string", "description": "ISO date YYYY-MM-DD (default today UTC)."},
            },
            "required": ["quality"],
        },
    },
    {
        "name": "schedule_leitner_box",
        "description": "Advance or reset a card in a Leitner box system and compute the next due date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "box": {"type": "integer", "description": "Current box number (1-indexed, default 1)."},
                "correct": {"type": "boolean", "description": "Whether the card was answered correctly."},
                "intervals": {"type": "array", "items": {"type": "integer"}, "description": "Day intervals per box."},
                "review_date": {"type": "string", "description": "ISO date YYYY-MM-DD."},
            },
            "required": ["correct"],
        },
    },
    {
        "name": "export_quiz_html",
        "description": "Render a trivia/flashcard deck as a standalone zero-CDN printable HTML quiz sheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cards": {"type": "array", "items": {"type": "object"}, "description": "List of card dicts."},
                "title": {"type": "string", "description": "Quiz sheet title."},
                "include_answers": {"type": "boolean", "description": "Include detached answer key (default true)."},
                "shuffle_seed": {"type": "integer", "description": "Optional seed to shuffle question order."},
            },
            "required": ["cards"],
        },
    },
]


def _norm_stem(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u4e00-\u9fff ]+", "", text.lower())).strip()


def _parse_date(date_str: str | None) -> dt.date:
    if not date_str:
        return dt.date(2026, 1, 1)
    return dt.date.fromisoformat(date_str.strip())


def audit_trivia_deck(cards: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate MCQ/cloze/QA cards for duplicate stems, bad answers, and distractor balance."""
    if not cards:
        raise ValueError("cards list cannot be empty.")
    issues: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_stems: dict[str, int] = {}
    type_counts: Counter[str] = Counter()
    answer_positions: Counter[int] = Counter()
    tag_counts: Counter[str] = Counter()

    for idx, card in enumerate(cards):
        cid = str(card.get("id", f"card_{idx + 1}")).strip()
        if cid in seen_ids:
            issues.append({"severity": "error", "code": "duplicate_id", "card": cid, "message": f"Duplicate card id '{cid}'."})
        seen_ids.add(cid)

        ctype = str(card.get("type", "mcq" if card.get("options") else "qa")).strip().lower()
        type_counts[ctype] += 1
        stem = str(card.get("question", card.get("stem", ""))).strip()
        if not stem:
            issues.append({"severity": "error", "code": "empty_stem", "card": cid, "message": "Card question/stem is empty."})
        else:
            norm = _norm_stem(stem)
            if norm in seen_stems:
                issues.append({"severity": "warning", "code": "duplicate_stem", "card": cid, "message": f"Question stem duplicates card index {seen_stems[norm]}."})
            seen_stems[norm] = idx

        for tag in card.get("tags", []) or []:
            tag_counts[str(tag)] += 1

        if ctype == "mcq":
            options = list(card.get("options", []) or [])
            if len(options) < 2:
                issues.append({"severity": "error", "code": "too_few_options", "card": cid, "message": f"MCQ needs >= 2 options, got {len(options)}."})
                continue
            opt_texts = [str(o).strip() for o in options]
            if len(set(t.lower() for t in opt_texts)) != len(opt_texts):
                issues.append({"severity": "error", "code": "duplicate_option", "card": cid, "message": "MCQ contains duplicate option text."})
            ans_idx = card.get("answer_index")
            if ans_idx is None or not (0 <= int(ans_idx) < len(opt_texts)):
                issues.append({"severity": "error", "code": "invalid_answer_index", "card": cid, "message": f"Invalid answer_index {ans_idx!r}."})
            else:
                ai = int(ans_idx)
                answer_positions[ai] += 1
                ans_len = len(opt_texts[ai])
                distractor_lens = [len(t) for j, t in enumerate(opt_texts) if j != ai]
                avg_d = sum(distractor_lens) / max(1, len(distractor_lens))
                if avg_d >= 4 and (ans_len > avg_d * 2.2 or (ans_len >= 3 and avg_d > ans_len * 2.2)):
                    issues.append({"severity": "warning", "code": "length_cue_bias", "card": cid, "message": "Correct option length differs sharply from distractors (possible cue)."})
        elif ctype == "cloze":
            if "{{" not in stem and "___" not in stem:
                issues.append({"severity": "warning", "code": "missing_blank_marker", "card": cid, "message": "Cloze card lacks '{{...}}' or '___' blank marker."})
            if not str(card.get("answer", "")).strip():
                issues.append({"severity": "error", "code": "missing_answer", "card": cid, "message": "Cloze card missing 'answer'."})
        else:
            if not str(card.get("answer", "")).strip():
                issues.append({"severity": "error", "code": "missing_answer", "card": cid, "message": "QA card missing 'answer'."})

    total_mcq = sum(answer_positions.values())
    if total_mcq >= 4:
        max_share = max(answer_positions.values()) / total_mcq
        if max_share > 0.6:
            issues.append({"severity": "warning", "code": "answer_position_bias", "card": "deck", "message": f"One MCQ answer slot accounts for {max_share:.0%} of items."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "valid": errors == 0,
        "card_count": len(cards),
        "type_counts": dict(type_counts),
        "answer_position_counts": dict(sorted(answer_positions.items())),
        "top_tags": dict(tag_counts.most_common(10)),
        "error_count": errors,
        "warning_count": warnings,
        "issues": issues,
    }


def schedule_sm2_review(
    quality: int,
    repetitions: int = 0,
    interval_days: int = 0,
    ease_factor: float = 2.5,
    review_date: str | None = None,
) -> dict[str, Any]:
    """Compute the next SM-2 spaced-repetition state and due date."""
    q = int(quality)
    if q < 0 or q > 5:
        raise ValueError("quality must be an integer between 0 and 5.")
    reps = max(0, int(repetitions))
    interval = max(0, int(interval_days))
    ef = float(ease_factor)
    base_date = _parse_date(review_date)

    if q < 3:
        new_reps = 0
        new_interval = 1
    else:
        if reps == 0:
            new_interval = 1
        elif reps == 1:
            new_interval = 6
        else:
            new_interval = max(1, round(interval * ef))
        new_reps = reps + 1

    new_ef = ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    new_ef = max(1.3, round(new_ef, 4))
    due = base_date + dt.timedelta(days=new_interval)
    return {
        "algorithm": "SM-2",
        "quality": q,
        "lapsed": q < 3,
        "repetitions": new_reps,
        "interval_days": new_interval,
        "ease_factor": new_ef,
        "review_date": base_date.isoformat(),
        "next_due_date": due.isoformat(),
    }


def schedule_leitner_box(
    box: int = 1,
    correct: bool = True,
    intervals: list[int] | None = None,
    review_date: str | None = None,
) -> dict[str, Any]:
    """Advance or reset a card inside a Leitner spaced-repetition box deck."""
    schedule = [int(d) for d in (intervals if intervals else DEFAULT_LEITNER_DAYS)]
    if not schedule or any(d < 1 for d in schedule):
        raise ValueError("intervals must contain positive integer day counts.")
    max_box = len(schedule)
    curr = max(1, min(max_box, int(box)))
    next_box = min(max_box, curr + 1) if correct else 1
    wait_days = schedule[next_box - 1]
    base_date = _parse_date(review_date)
    due = base_date + dt.timedelta(days=wait_days)
    return {
        "algorithm": "Leitner",
        "previous_box": curr,
        "next_box": next_box,
        "max_box": max_box,
        "correct": bool(correct),
        "interval_days": wait_days,
        "review_date": base_date.isoformat(),
        "next_due_date": due.isoformat(),
    }


def export_quiz_html(
    cards: list[dict[str, Any]],
    title: str = "Trivia Quiz Sheet",
    include_answers: bool = True,
    shuffle_seed: int | None = None,
) -> dict[str, Any]:
    """Render a standalone zero-CDN printable HTML quiz sheet and optional answer key."""
    if not cards:
        raise ValueError("cards list cannot be empty.")
    ordered = [dict(c) for c in cards]
    if shuffle_seed is not None:
        random.Random(shuffle_seed).shuffle(ordered)
    letters = "ABCDEFGHIJ"
    q_blocks: list[str] = []
    a_items: list[str] = []

    for i, card in enumerate(ordered, start=1):
        stem = html.escape(str(card.get("question", card.get("stem", ""))))
        options = list(card.get("options", []) or [])
        if options:
            opt_html = "".join(
                f"<li><b>{letters[j]}.</b> {html.escape(str(opt))}</li>" for j, opt in enumerate(options[:10])
            )
            q_blocks.append(f"<div class='q'><p><b>{i}.</b> {stem}</p><ul>{opt_html}</ul></div>")
            ai = card.get("answer_index")
            if ai is not None and 0 <= int(ai) < len(options):
                ans_label = f"{letters[int(ai)]}. {html.escape(str(options[int(ai)]))}"
            else:
                ans_label = html.escape(str(card.get("answer", "")))
        else:
            q_blocks.append(f"<div class='q'><p><b>{i}.</b> {stem}</p><div class='line'></div></div>")
            ans_label = html.escape(str(card.get("answer", "")))
        a_items.append(f"<li><b>{i}.</b> {ans_label}</li>")

    ans_section = f"<section class='keys'><h2>Answer Key</h2><ol>{''.join(a_items)}</ol></section>" if include_answers else ""
    esc_title = html.escape(title, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 28px; color: #0f172a; line-height: 1.5; }}
  .q {{ margin-bottom: 16px; page-break-inside: avoid; }}
  ul {{ list-style: none; padding-left: 18px; margin: 4px 0; }}
  .line {{ border-bottom: 1px solid #94a3b8; height: 22px; max-width: 420px; }}
  .keys {{ margin-top: 28px; border-top: 2px solid #cbd5e1; padding-top: 12px; page-break-before: auto; }}
</style>
</head>
<body>
<h1>{esc_title}</h1>
{''.join(q_blocks)}
{ans_section}
</body>
</html>"""
    return {"title": title, "question_count": len(ordered), "zero_cdn": True, "include_answers": include_answers, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding trivia deck function."""
    args = arguments or {}
    if name == "audit_trivia_deck":
        return audit_trivia_deck(cards=list(args["cards"]))
    if name == "schedule_sm2_review":
        return schedule_sm2_review(
            quality=int(args["quality"]),
            repetitions=int(args.get("repetitions", 0)),
            interval_days=int(args.get("interval_days", 0)),
            ease_factor=float(args.get("ease_factor", 2.5)),
            review_date=args.get("review_date"),
        )
    if name == "schedule_leitner_box":
        return schedule_leitner_box(
            box=int(args.get("box", 1)),
            correct=bool(args["correct"]),
            intervals=args.get("intervals"),
            review_date=args.get("review_date"),
        )
    if name == "export_quiz_html":
        return export_quiz_html(
            cards=list(args["cards"]),
            title=str(args.get("title", "Trivia Quiz Sheet")),
            include_answers=bool(args.get("include_answers", True)),
            shuffle_seed=args.get("shuffle_seed"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Spaced-Repetition Flashcard & Trivia Deck Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
