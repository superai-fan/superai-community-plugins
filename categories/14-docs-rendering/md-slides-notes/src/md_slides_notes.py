"""Presenter script parser, talk-time cue scheduler, and printable sheet renderer."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-slides-notes"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_HEADING_PAT = r"^#{1,3}\s+(.+?)\s*$"
_DURATION_PAT = r"<!--\s*duration\s*[:=]\s*(\d+(?:\.\d+)?)\s*(s|sec|m|min)?\s*-->"
_NOTE_COMMENT_PAT = r"<!--\s*notes?\s*[:]\s*(.*?)\s*-->"
_CJK_PAT = r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]"
_EN_WORD_PAT = r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_slide_notes",
        "description": "Parse a Markdown slide deck into structured slides, titles, explicit durations, and speaker notes.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "compute_talk_schedule",
        "description": "Compute per-slide talk time, cumulative MM:SS cues, and overtime flags against target minutes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "target_minutes": {"type": "number"},
                "en_wpm": {"type": "number"},
                "cjk_cpm": {"type": "number"},
                "transition_sec": {"type": "number"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_presenter_markdown",
        "description": "Generate a rehearsal-ready Markdown cue sheet with timestamps and speaker script.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "target_minutes": {"type": "number"},
                "title": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_presenter_html",
        "description": "Render a zero-CDN printable HTML presenter script and cue-timing sheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "target_minutes": {"type": "number"},
                "title": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def _fmt_mmss(total_seconds: float) -> str:
    secs = max(0, int(round(total_seconds)))
    mins, rem = divmod(secs, 60)
    return f"{mins:02d}:{rem:02d}"


def _count_units(text: str) -> tuple[int, int]:
    en_words = len(re.findall(_EN_WORD_PAT, text))
    cjk_chars = len(re.findall(_CJK_PAT, text))
    return en_words, cjk_chars


def _split_raw_slides(markdown: str) -> list[str]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    # Strip optional YAML frontmatter at top.
    start_idx = 0
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() == "---":
                start_idx = j + 1
                break

    slides: list[list[str]] = []
    cur: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in lines[start_idx:]:
        fm = re.match(_FENCE_PAT, line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            cur.append(line)
            continue
        if not in_fence and line.strip() == "---":
            slides.append(cur)
            cur = []
            continue
        cur.append(line)
    slides.append(cur)
    return ["\n".join(chunk).strip() for chunk in slides if "\n".join(chunk).strip()]


def _parse_single_slide(raw: str, index: int) -> dict[str, Any]:
    explicit_sec: float | None = None
    dm = re.search(_DURATION_PAT, raw, flags=re.IGNORECASE)
    if dm:
        num = float(dm.group(1))
        unit = (dm.group(2) or "s").lower()
        explicit_sec = num * 60.0 if unit.startswith("m") else num

    comment_notes: list[str] = []
    for nm in re.finditer(_NOTE_COMMENT_PAT, raw, flags=re.IGNORECASE | re.DOTALL):
        note_body = nm.group(1).strip()
        if note_body:
            comment_notes.append(note_body)

    cleaned = re.sub(_DURATION_PAT, "", raw, flags=re.IGNORECASE)
    cleaned = re.sub(_NOTE_COMMENT_PAT, "", cleaned, flags=re.IGNORECASE | re.DOTALL)

    lines = cleaned.splitlines()
    body_lines: list[str] = []
    note_lines: list[str] = []
    in_note = False
    title = ""

    for line in lines:
        stripped = line.strip()
        if not in_note and re.match(r"^note\s*:\s*", stripped, flags=re.IGNORECASE):
            in_note = True
            first = re.sub(r"^note\s*:\s*", "", stripped, flags=re.IGNORECASE).strip()
            if first:
                note_lines.append(first)
            continue
        if in_note:
            note_lines.append(line.rstrip())
        else:
            if not title:
                hm = re.match(_HEADING_PAT, stripped)
                if hm:
                    title = hm.group(1).strip()
            body_lines.append(line.rstrip())

    if comment_notes:
        note_lines.extend(comment_notes)

    body_text = "\n".join(body_lines).strip()
    note_text = "\n".join(note_lines).strip()
    en_w, cjk_c = _count_units(note_text)
    body_en, body_cjk = _count_units(body_text)
    return {
        "index": index,
        "title": title or f"Slide {index}",
        "body": body_text,
        "notes": note_text,
        "has_notes": bool(note_text),
        "explicit_seconds": explicit_sec,
        "note_en_words": en_w,
        "note_cjk_chars": cjk_c,
        "body_units": body_en + body_cjk,
    }


def parse_slide_notes(markdown: str) -> dict[str, Any]:
    """Parse all slides and speaker notes from a Markdown deck."""
    raw_slides = _split_raw_slides(markdown)
    slides = [_parse_single_slide(chunk, idx) for idx, chunk in enumerate(raw_slides, start=1)]
    missing_notes = [s["index"] for s in slides if not s["has_notes"]]
    return {
        "slide_count": len(slides),
        "slides_with_notes": len(slides) - len(missing_notes),
        "missing_note_slides": missing_notes,
        "slides": slides,
    }


def compute_talk_schedule(
    markdown: str,
    target_minutes: float = 15.0,
    en_wpm: float = 135.0,
    cjk_cpm: float = 210.0,
    transition_sec: float = 5.0,
) -> dict[str, Any]:
    """Build cumulative cue timestamps and flag overtime against target slot."""
    if target_minutes <= 0:
        raise ValueError("target_minutes must be positive")
    if en_wpm <= 0 or cjk_cpm <= 0:
        raise ValueError("speaking rates must be positive")
    if transition_sec < 0:
        raise ValueError("transition_sec must be >= 0")

    parsed = parse_slide_notes(markdown)
    target_sec = target_minutes * 60.0
    elapsed = 0.0
    schedule: list[dict[str, Any]] = []
    warnings: list[str] = []

    for s in parsed["slides"]:
        if s["explicit_seconds"] is not None:
            est_sec = float(s["explicit_seconds"])
            source = "explicit"
        elif s["has_notes"]:
            est_sec = (s["note_en_words"] / en_wpm) * 60.0 + (s["note_cjk_chars"] / cjk_cpm) * 60.0
            est_sec = max(10.0, est_sec)
            source = "notes"
        else:
            est_sec = max(15.0, (s["body_units"] / en_wpm) * 60.0 * 0.8)
            source = "body_fallback"
            warnings.append(f"Slide {s['index']} ({s['title']}) has no speaker notes")

        start_sec = elapsed
        end_sec = start_sec + est_sec
        elapsed = end_sec + (transition_sec if s["index"] < parsed["slide_count"] else 0.0)
        schedule.append(
            {
                "index": s["index"],
                "title": s["title"],
                "start_cue": _fmt_mmss(start_sec),
                "end_cue": _fmt_mmss(end_sec),
                "duration_seconds": round(est_sec, 1),
                "estimate_source": source,
                "over_target": end_sec > target_sec,
                "notes": s["notes"],
            }
        )

    overtime_sec = round(elapsed - target_sec, 1)
    is_overtime = overtime_sec > 0
    if is_overtime:
        warnings.append(f"Deck exceeds {target_minutes:g} min slot by {overtime_sec:.1f}s")

    return {
        "slide_count": parsed["slide_count"],
        "target_seconds": round(target_sec, 1),
        "total_seconds": round(elapsed, 1),
        "total_formatted": _fmt_mmss(elapsed),
        "buffer_seconds": round(target_sec - elapsed, 1),
        "overtime": is_overtime,
        "warnings": warnings,
        "schedule": schedule,
    }


def render_presenter_markdown(
    markdown: str,
    target_minutes: float = 15.0,
    title: str = "Presenter Cue Sheet",
) -> dict[str, Any]:
    """Emit a rehearsal-ready Markdown cue sheet with timestamps and scripts."""
    sched = compute_talk_schedule(markdown, target_minutes=target_minutes)
    status = "OVERTIME" if sched["overtime"] else "ON TIME"
    lines = [
        f"# {title}",
        "",
        f"- **Slides:** {sched['slide_count']} | **Estimated:** {sched['total_formatted']} / {target_minutes:g}:00 ({status})",
        "",
        "| # | Cue | Duration | Slide | Source |",
        "| ---: | :---: | ---: | --- | :---: |",
    ]
    for item in sched["schedule"]:
        flag = " (!)" if item["over_target"] else ""
        lines.append(
            f"| {item['index']} | `{item['start_cue']}-{item['end_cue']}` | "
            f"{item['duration_seconds']:.0f}s | {item['title']}{flag} | {item['estimate_source']} |"
        )
    lines.append("")
    for item in sched["schedule"]:
        lines.append(f"## [{item['start_cue']}] {item['index']}. {item['title']}")
        lines.append("")
        lines.append(item["notes"] if item["notes"] else "_(No speaker note provided)_")
        lines.append("")
    return {
        "markdown": "\n".join(lines).rstrip() + "\n",
        "total_formatted": sched["total_formatted"],
        "overtime": sched["overtime"],
    }


def render_presenter_html(
    markdown: str,
    target_minutes: float = 15.0,
    title: str = "Presenter Cue Sheet",
) -> dict[str, Any]:
    """Render a zero-CDN printable HTML presenter script and cue sheet."""
    sched = compute_talk_schedule(markdown, target_minutes=target_minutes)
    esc = html.escape
    badge_bg = "#fee2e2" if sched["overtime"] else "#dcfce7"
    badge_fg = "#991b1b" if sched["overtime"] else "#166534"
    status = "OVERTIME" if sched["overtime"] else "ON TIME"

    cards: list[str] = []
    for item in sched["schedule"]:
        border = "#dc2626" if item["over_target"] else "#cbd5e1"
        note_html = esc(item["notes"]).replace("\n", "<br>") if item["notes"] else "<em>No speaker note.</em>"
        cards.append(
            f'<article style="border:1px solid {border};border-radius:8px;padding:12px 14px;margin-bottom:10px;page-break-inside:avoid">'
            f'<div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:6px">'
            f'<strong>{item["index"]}. {esc(item["title"])}</strong>'
            f'<span style="font-family:monospace;color:#334155">{esc(item["start_cue"])} - {esc(item["end_cue"])} ({item["duration_seconds"]:.0f}s)</span>'
            f"</div>"
            f'<p style="margin:0;font-size:14px;line-height:1.5;color:#0f172a">{note_html}</p>'
            f"</article>"
        )

    doc = (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{esc(title)}</title></head>"
        '<body style="font-family:system-ui,sans-serif;max-width:820px;margin:24px auto;padding:0 16px;color:#0f172a">'
        f'<header style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">'
        f'<h1 style="margin:0;font-size:20px">{esc(title)}</h1>'
        f'<span style="background:{badge_bg};color:{badge_fg};padding:4px 10px;border-radius:999px;font-size:12px;font-weight:700">'
        f"{esc(sched['total_formatted'])} / {target_minutes:g}:00 · {status}</span></header>"
        + "".join(cards)
        + "</body></html>"
    )
    return {
        "html": doc,
        "slide_count": sched["slide_count"],
        "overtime": sched["overtime"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "parse_slide_notes":
        return parse_slide_notes(args.get("markdown", ""))
    if name == "compute_talk_schedule":
        return compute_talk_schedule(
            args.get("markdown", ""),
            target_minutes=float(args.get("target_minutes", 15.0)),
            en_wpm=float(args.get("en_wpm", 135.0)),
            cjk_cpm=float(args.get("cjk_cpm", 210.0)),
            transition_sec=float(args.get("transition_sec", 5.0)),
        )
    if name == "render_presenter_markdown":
        return render_presenter_markdown(
            args.get("markdown", ""),
            target_minutes=float(args.get("target_minutes", 15.0)),
            title=str(args.get("title", "Presenter Cue Sheet")),
        )
    if name == "render_presenter_html":
        return render_presenter_html(
            args.get("markdown", ""),
            target_minutes=float(args.get("target_minutes", 15.0)),
            title=str(args.get("title", "Presenter Cue Sheet")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Slide presenter script & timing CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
