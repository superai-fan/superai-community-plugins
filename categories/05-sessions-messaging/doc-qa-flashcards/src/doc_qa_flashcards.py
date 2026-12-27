"""Doc QA Flashcards: Q&A pairs, cloze deletions, key dates/numbers, and SM-2 study deck JSON."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-qa-flashcards"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_qa_pairs",
        "description": "Extract explicit Q&A pairs from FAQ blocks or dialogue lines.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Transcript or document text."}},
            "required": ["text"],
        },
    },
    {
        "name": "generate_cloze_cards",
        "description": "Generate Anki-style {{c1::...}} cloze-deletion flashcards from declarative facts.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Source text."},
                "max_cards": {"type": "integer", "description": "Max cloze cards (default 8)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "extract_fact_cards",
        "description": "Extract atomic recall cards for key dates, percentages, and measured figures.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Source text."},
                "max_cards": {"type": "integer", "description": "Max fact cards (default 8)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "build_study_deck",
        "description": "Combine and deduplicate Q&A, cloze, and fact cards into an SM-2-ready study deck JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Source transcript or doc."},
                "deck_name": {"type": "string", "description": "Deck title (default Study Deck)."},
                "max_cards": {"type": "integer", "description": "Max total cards (default 15)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "render_deck_report",
        "description": "Render generated study deck as Markdown sheet or JSON payload.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Source text."},
                "deck_name": {"type": "string", "description": "Deck title."},
                "max_cards": {"type": "integer", "description": "Max total cards (default 15)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["text"],
        },
    },
]

_QA_Q_RE = re.compile(r"^\s*(?:Q|Question|问)\s*[:：]\s*(.+)$", re.IGNORECASE)
_QA_A_RE = re.compile(r"^\s*(?:A|Answer|答)\s*[:：]\s*(.+)$", re.IGNORECASE)
_DEF_RE = re.compile(r"^([A-Za-z][A-Za-z0-9\s-]{2,35}?)\s+(?:is\s+(?:a|an|the)|means|refers\s+to)\s+(.+)$", re.IGNORECASE)
_ZH_DEF_RE = re.compile(r"^([\u4e00-\u9fffA-Za-z0-9]{2,12})\s*(?:是指|定义为)\s*(.+)$")
_FACT_RE = re.compile(r"(\b20\d{2}-\d{2}-\d{2}\b|\b\d+(?:\.\d+)?%|\b\d+(?:\.\d+)?\s*(?:ms|s|sec|min|hours?|days?|MB|GB|USD)\b)", re.IGNORECASE)


def _sentences(text: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        for part in re.split(r"(?<=[.!?。！？])\s*", s):
            p = part.strip()
            if len(p) >= 12:
                out.append(p)
    return out


def extract_qa_pairs(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    cards: list[dict[str, Any]] = []
    pending_q: str | None = None

    for line in lines:
        qm = _QA_Q_RE.match(line)
        if qm:
            pending_q = qm.group(1).strip()
            continue
        am = _QA_A_RE.match(line)
        if am and pending_q:
            cards.append({"card_type": "qa", "front": pending_q, "back": am.group(1).strip()})
            pending_q = None
            continue
        if line.endswith("?") or line.endswith("？"):
            pending_q = line
            continue
        if pending_q:
            cards.append({"card_type": "qa", "front": pending_q, "back": line})
            pending_q = None

    return {"pair_count": len(cards), "cards": cards}


def generate_cloze_cards(text: str, max_cards: int = 8) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    cards: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sent in _sentences(text):
        if _QA_Q_RE.match(sent) or _QA_A_RE.match(sent):
            continue
        dm = _DEF_RE.match(sent)
        zm = _ZH_DEF_RE.match(sent)
        target = None
        if dm:
            target = dm.group(1).strip()
        elif zm:
            target = zm.group(1).strip()
        else:
            fm = _FACT_RE.search(sent)
            if fm:
                target = fm.group(1).strip()
        if not target:
            continue
        cloze_text = sent.replace(target, f"{{{{c1::{target}}}}}", 1)
        if cloze_text.lower() in seen:
            continue
        seen.add(cloze_text.lower())
        cards.append({"card_type": "cloze", "front": cloze_text, "back": target})
        if len(cards) >= max(1, int(max_cards)):
            break
    return {"card_count": len(cards), "cards": cards}


def extract_fact_cards(text: str, max_cards: int = 8) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    cards: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sent in _sentences(text):
        fm = _FACT_RE.search(sent)
        if not fm:
            continue
        val = fm.group(1).strip()
        masked = sent.replace(val, "____", 1)
        if masked.lower() in seen:
            continue
        seen.add(masked.lower())
        cards.append({
            "card_type": "fact",
            "front": f"Fill the exact value: {masked}",
            "back": val,
            "source_fact": val,
        })
        if len(cards) >= max(1, int(max_cards)):
            break
    return {"card_count": len(cards), "cards": cards}


def build_study_deck(text: str, deck_name: str = "Study Deck", max_cards: int = 15) -> dict[str, Any]:
    qa = extract_qa_pairs(text)["cards"]
    cloze = generate_cloze_cards(text, max_cards=max_cards)["cards"]
    facts = extract_fact_cards(text, max_cards=max_cards)["cards"]

    merged: list[dict[str, Any]] = []
    seen_front: set[str] = set()
    for card in qa + cloze + facts:
        key = card["front"].strip().lower()
        if key in seen_front:
            continue
        seen_front.add(key)
        merged.append({
            "card_id": f"CARD-{len(merged) + 1:03d}",
            **card,
            "sm2": {"repetitions": 0, "interval_days": 1, "ease_factor": 2.5},
        })
        if len(merged) >= max(1, int(max_cards)):
            break

    type_counts: dict[str, int] = {}
    for c in merged:
        type_counts[c["card_type"]] = type_counts.get(c["card_type"], 0) + 1
    return {
        "deck_name": str(deck_name or "Study Deck").strip(),
        "card_count": len(merged),
        "type_counts": type_counts,
        "cards": merged,
    }


def render_deck_report(
    text: str,
    deck_name: str = "Study Deck",
    max_cards: int = 15,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    deck = build_study_deck(text, deck_name=deck_name, max_cards=max_cards)
    if fmt == "json":
        return {"format": "json", "report": deck}
    lines = [
        f"# Study Deck: {deck['deck_name']}",
        "",
        f"- **Cards**: {deck['card_count']} ({deck['type_counts']})",
        "",
    ]
    for c in deck["cards"]:
        lines.append(f"### {c['card_id']} (`{c['card_type']}`)")
        lines.append(f"- **Front**: {c['front']}")
        lines.append(f"- **Back**: {c['back']}")
        lines.append("")
    return {"format": "markdown", "markdown": "\n".join(lines).strip(), "summary": deck}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_qa_pairs":
            res = extract_qa_pairs(params.get("text", ""))
        elif name == "generate_cloze_cards":
            res = generate_cloze_cards(params.get("text", ""), int(params.get("max_cards", 8)))
        elif name == "extract_fact_cards":
            res = extract_fact_cards(params.get("text", ""), int(params.get("max_cards", 8)))
        elif name == "build_study_deck":
            res = build_study_deck(params.get("text", ""), params.get("deck_name", "Study Deck"), int(params.get("max_cards", 15)))
        elif name == "render_deck_report":
            res = render_deck_report(params.get("text", ""), params.get("deck_name", "Study Deck"), int(params.get("max_cards", 15)), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Doc QA Flashcards CLI")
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
