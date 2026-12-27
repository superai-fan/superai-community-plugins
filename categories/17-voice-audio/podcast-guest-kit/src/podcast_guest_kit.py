"""Podcast Guest Prep Brief & Question Builder using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-podcast-guest-kit"

CHECKLIST_BASE = [
    {"category": "audio", "item": "Wear wired closed-back headphones to prevent echo bleed."},
    {"category": "audio", "item": "Confirm external microphone is selected as input (not laptop mic)."},
    {"category": "environment", "item": "Record in a quiet room with soft furnishings; silence fans/AC if possible."},
    {"category": "environment", "item": "Set phone and desktop notifications to Do Not Disturb."},
    {"category": "backup", "item": "Record a local WAV backup track if your setup allows (48 kHz / 24-bit)."},
    {"category": "etiquette", "item": "Leave a 1-second pause before answering so clean edit points stay intact."},
]

FORMAT_EXTRAS: dict[str, list[dict[str, str]]] = {
    "remote": [
        {"category": "network", "item": "Use wired Ethernet or strong 5 GHz Wi-Fi; close cloud-sync apps."},
        {"category": "audio", "item": "Run a 15-second clap sync and room-tone sample before starting."},
    ],
    "in_studio": [
        {"category": "audio", "item": "Keep a consistent fist-width distance (10-15 cm) from the microphone."},
        {"category": "environment", "item": "Remove rattling jewelry, watches, or noisy water bottles from the desk."},
    ],
    "panel": [
        {"category": "etiquette", "item": "Introduce speakers by name early so listeners distinguish voices."},
        {"category": "audio", "item": "Assign distinct multitrack channels per guest for clean leveling."},
    ],
}

CLOSED_STARTERS = ("is ", "are ", "do ", "does ", "did ", "can ", "will ", "have you ", "would you ")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_guest_brief",
        "description": "Compile a complete Markdown guest prep brief with bio, time-boxed questions, and checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "show_name": {"type": "string"},
                "episode_topic": {"type": "string"},
                "guest_name": {"type": "string"},
                "guest_bio": {"type": "string", "default": ""},
                "target_minutes": {"type": "integer", "default": 45},
                "recording_date": {"type": "string", "default": "TBD"},
                "recording_format": {"type": "string", "enum": ["remote", "in_studio", "panel"], "default": "remote"},
                "questions": {"type": "array", "items": {"type": "object"}},
                "host_name": {"type": "string", "default": "Host"},
            },
            "required": ["show_name", "episode_topic", "guest_name", "questions"],
        },
    },
    {
        "name": "validate_question_timing",
        "description": "Validate time-boxed interview question arcs for runtime fit, section balance, and open-ended quality.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "questions": {"type": "array", "items": {"type": "object"}},
                "target_minutes": {"type": "integer", "default": 45},
                "buffer_minutes": {"type": "number", "default": 5.0},
            },
            "required": ["questions"],
        },
    },
    {
        "name": "generate_tech_checklist",
        "description": "Generate a tailored recording checklist for remote, in_studio, or panel episodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["remote", "in_studio", "panel"], "default": "remote"},
                "include_video": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "build_thank_you_kit",
        "description": "Generate bilingual EN/ZH post-recording thank-you notes and guest-shareable promo blurbs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "show_name": {"type": "string"},
                "episode_title": {"type": "string"},
                "guest_name": {"type": "string"},
                "episode_url": {"type": "string", "default": "https://example.org/episode"},
                "key_takeaways": {"type": "array", "items": {"type": "string"}},
                "host_name": {"type": "string", "default": "Host"},
            },
            "required": ["show_name", "episode_title", "guest_name"],
        },
    },
]


def generate_tech_checklist(format: str = "remote", include_video: bool = False) -> dict[str, Any]:
    """Generate a structured recording checklist for the given podcast format."""
    if format not in FORMAT_EXTRAS:
        raise ValueError(f"Unsupported format: {format}. Expected one of {list(FORMAT_EXTRAS.keys())}.")
    items = list(CHECKLIST_BASE) + list(FORMAT_EXTRAS[format])
    if include_video:
        items.append({"category": "video", "item": "Position camera at eye level with soft front lighting (avoid backlighting)."})
        items.append({"category": "video", "item": "Frame head and shoulders cleanly with tidy background."})
    md = "\n".join(f"- [ ] **[{it['category']}]** {it['item']}" for it in items)
    return {
        "format": format,
        "include_video": bool(include_video),
        "item_count": len(items),
        "items": items,
        "markdown": md,
    }


def validate_question_timing(
    questions: list[dict[str, Any]],
    target_minutes: int = 45,
    buffer_minutes: float = 5.0,
) -> dict[str, Any]:
    """Check interview question arc timing, phase balance, and closed yes/no phrasing."""
    if not questions:
        raise ValueError("questions must be a non-empty list.")
    if target_minutes <= 0:
        raise ValueError("target_minutes must be positive.")

    cursor = 0.0
    phase_totals: dict[str, float] = {}
    issues: list[dict[str, Any]] = []
    schedule: list[dict[str, Any]] = []

    for idx, q in enumerate(questions, start=1):
        prompt = str(q.get("prompt", "")).strip()
        if not prompt:
            issues.append({"question": idx, "severity": "error", "code": "empty_question", "detail": f"q={idx}"})
            continue
        mins = max(0.5, float(q.get("minutes", 5.0)))
        phase = str(q.get("phase", "core")).strip().lower()
        phase_totals[phase] = phase_totals.get(phase, 0.0) + mins

        low = prompt.lower()
        if any(low.startswith(st) for st in CLOSED_STARTERS) and "why" not in low and "how" not in low:
            issues.append({"question": idx, "severity": "warning", "code": "closed_question", "detail": prompt[:48]})
        if mins > 15.0:
            issues.append({"question": idx, "severity": "info", "code": "long_timebox", "detail": f"{mins}m"})

        start_min = cursor
        end_min = cursor + mins
        cursor = end_min
        schedule.append(
            {
                "index": idx,
                "phase": phase,
                "start_min": round(start_min, 1),
                "end_min": round(end_min, 1),
                "minutes": round(mins, 1),
                "prompt": prompt,
            }
        )

    usable = max(1.0, float(target_minutes) - max(0.0, float(buffer_minutes)))
    if cursor > target_minutes:
        issues.append({"question": 0, "severity": "error", "code": "over_target_runtime", "detail": f"{cursor:.1f}m > {target_minutes}m"})
    elif cursor > usable:
        issues.append({"question": 0, "severity": "warning", "code": "tight_buffer", "detail": f"{cursor:.1f}m leaves < {buffer_minutes}m buffer"})
    elif cursor < target_minutes * 0.65:
        issues.append({"question": 0, "severity": "warning", "code": "under_target_runtime", "detail": f"{cursor:.1f}m < 65% of {target_minutes}m"})

    if "warmup" not in phase_totals:
        issues.append({"question": 0, "severity": "info", "code": "missing_warmup", "detail": "Consider adding a warmup opener."})
    if "closing" not in phase_totals:
        issues.append({"question": 0, "severity": "info", "code": "missing_closing", "detail": "Consider adding a closing takeaway question."})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "question_count": len(schedule),
        "total_minutes": round(cursor, 1),
        "target_minutes": int(target_minutes),
        "buffer_remaining_minutes": round(target_minutes - cursor, 1),
        "phase_totals": {k: round(v, 1) for k, v in phase_totals.items()},
        "error_count": err_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": err_count == 0,
        "schedule": schedule,
        "issues": issues,
    }


def build_guest_brief(
    show_name: str,
    episode_topic: str,
    guest_name: str,
    questions: list[dict[str, Any]],
    guest_bio: str = "",
    target_minutes: int = 45,
    recording_date: str = "TBD",
    recording_format: str = "remote",
    host_name: str = "Host",
) -> dict[str, Any]:
    """Compile a Markdown podcast guest prep brief with timing and tech checklist."""
    timing = validate_question_timing(questions, target_minutes=target_minutes)
    checklist = generate_tech_checklist(format=recording_format)

    lines = [
        f"# Guest Prep Brief: {show_name}",
        "",
        f"- **Episode Topic:** {episode_topic}",
        f"- **Guest:** {guest_name}",
        f"- **Host:** {host_name}",
        f"- **Recording Date:** {recording_date}",
        f"- **Format:** `{recording_format}` | **Target Runtime:** ~{target_minutes} min (planned {timing['total_minutes']} min)",
        "",
    ]
    if guest_bio.strip():
        lines.extend(["## Guest Bio Draft", guest_bio.strip(), ""])

    lines.append("## Conversation Arc")
    for item in timing["schedule"]:
        lines.append(
            f"- **[{item['start_min']:.0f}–{item['end_min']:.0f}m | {item['phase']}]** {item['prompt']}"
        )
    lines.extend(["", "## Tech & Prep Checklist", checklist["markdown"], ""])

    return {
        "show_name": show_name,
        "guest_name": guest_name,
        "planned_minutes": timing["total_minutes"],
        "timing_passed": timing["passed"],
        "timing_issues": timing["issues"],
        "markdown": "\n".join(lines).strip() + "\n",
    }


def build_thank_you_kit(
    show_name: str,
    episode_title: str,
    guest_name: str,
    episode_url: str = "https://example.org/episode",
    key_takeaways: list[str] | None = None,
    host_name: str = "Host",
) -> dict[str, Any]:
    """Generate bilingual EN/ZH thank-you note and guest-shareable promo copy."""
    takeaways = [t.strip() for t in (key_takeaways or []) if t.strip()]
    bullets_en = "\n".join(f"- {t}" for t in takeaways) if takeaways else "- Insights from our conversation"
    bullets_zh = "\n".join(f"- {t}" for t in takeaways) if takeaways else "- 本期访谈的精彩洞见"

    email_en = (
        f"Subject: Thank you for joining {show_name}, {guest_name}!\n\n"
        f"Hi {guest_name},\n\n"
        f"Thank you so much for sharing your time on \"{episode_title}\". "
        f"Your episode is live here: {episode_url}\n\n"
        f"Highlights we loved:\n{bullets_en}\n\n"
        f"Warmly,\n{host_name} ({show_name})"
    )
    email_zh = (
        f"主题：感谢做客《{show_name}》，{guest_name}！\n\n"
        f"{guest_name} 您好：\n\n"
        f"非常感谢您做客本期节目《{episode_title}》！节目现已上线：{episode_url}\n\n"
        f"本期亮点回顾：\n{bullets_zh}\n\n"
        f"祝好！\n{host_name}（{show_name}）"
    )
    clean_tag = "#" + re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]", "", show_name)
    share_post_en = f"I joined {show_name} to talk about \"{episode_title}\" — listen here: {episode_url} {clean_tag}"
    share_post_zh = f"做客《{show_name}》，聊了《{episode_title}》，欢迎收听：{episode_url} {clean_tag}"

    return {
        "email_en": email_en,
        "email_zh": email_zh,
        "share_post_en": share_post_en,
        "share_post_zh": share_post_zh,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for podcast-guest-kit."""
    args = arguments or {}
    if name == "build_guest_brief":
        return build_guest_brief(**args)
    if name == "validate_question_timing":
        return validate_question_timing(**args)
    if name == "generate_tech_checklist":
        return generate_tech_checklist(**args)
    if name == "build_thank_you_kit":
        return build_thank_you_kit(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Guest Prep Brief & Question Builder CLI")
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
