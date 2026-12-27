"""Podcast Episode Title, Hook & Chapter Lab using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-episode-seo-titles"

CLICKBAIT_PHRASES = (
    "you won't believe",
    "shocking",
    "mind-blowing",
    "insane trick",
    "secret they hide",
    "click here",
    "must listen now",
    "震惊",
    "必看",
    "速看",
    "不敢相信",
)

VAGUE_CHAPTERS = {
    "intro", "introduction", "part 1", "part 2", "part 3", "topic", "topic 1",
    "topic 2", "discussion", "chat", "misc", "other", "end", "outro", "segment",
    "开场", "第一部分", "第二部分", "其他", "结尾", "闲聊",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_episode_title",
        "description": "Score a podcast episode title for app truncation limits, keyword placement, and click-clarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "target_keywords": {"type": "array", "items": {"type": "string"}},
                "episode_number": {"type": "integer"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "compare_title_variants",
        "description": "Score and rank multiple candidate episode titles side-by-side.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "titles": {"type": "array", "items": {"type": "string"}},
                "target_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["titles"],
        },
    },
    {
        "name": "audit_chapter_names",
        "description": "Audit podcast chapter titles for vagueness, duplicates, length, and pacing balance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chapters": {
                    "type": "array",
                    "description": "List of {start_sec, title} dicts.",
                    "items": {"type": "object"},
                },
                "total_duration_sec": {"type": "number"},
                "max_title_chars": {"type": "integer", "default": 48},
            },
            "required": ["chapters"],
        },
    },
    {
        "name": "build_social_promo_copy",
        "description": "Generate short post, newsletter blurb, and hashtags from episode metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "summary": {"type": "string"},
                "episode_url": {"type": "string", "default": "https://example.org/episode"},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "guest": {"type": "string", "default": ""},
                "short_limit": {"type": "integer", "default": 240},
            },
            "required": ["title", "summary"],
        },
    },
]


def _visual_len(text: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in text)


def score_episode_title(
    title: str,
    target_keywords: list[str] | None = None,
    episode_number: int | None = None,
) -> dict[str, Any]:
    """Score a podcast episode title on length, truncation safety, keywords, and clarity."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string.")
    clean = re.sub(r"\s+", " ", title.strip())
    char_len = len(clean)
    low = clean.lower()
    keywords = [k.strip() for k in (target_keywords or []) if k.strip()]

    score = 65.0
    notes: list[str] = []

    if 28 <= char_len <= 58:
        score += 15.0
        notes.append("Optimal length for podcast apps.")
    elif char_len < 18:
        score -= 10.0
        notes.append("Title is too short to convey episode value.")
    elif char_len > 80:
        score -= 18.0
        notes.append("Exceeds Spotify 80-char display window.")
    elif char_len > 60:
        score -= 8.0
        notes.append("May truncate in Apple Podcasts (60-char window).")

    truncation = {
        "mobile_45": clean[:42] + "..." if char_len > 45 else clean,
        "apple_60": clean[:57] + "..." if char_len > 60 else clean,
        "spotify_80": clean[:77] + "..." if char_len > 80 else clean,
        "truncated_mobile": char_len > 45,
        "truncated_apple": char_len > 60,
        "truncated_spotify": char_len > 80,
    }

    matched_kw: list[str] = []
    front_loaded = False
    if keywords:
        for kw in keywords:
            pos = low.find(kw.lower())
            if pos >= 0:
                matched_kw.append(kw)
                if pos <= 32:
                    front_loaded = True
        coverage = len(matched_kw) / len(keywords)
        score += coverage * 15.0
        if front_loaded:
            score += 5.0
            notes.append("Target keyword appears in the opening 32 chars.")
        elif matched_kw:
            notes.append("Consider moving a primary keyword closer to the start.")
        else:
            score -= 10.0
            notes.append("Missing target keywords.")

    if re.search(r"\b\d+\b", clean):
        score += 4.0
    if re.search(r"^(?:ep\.?|episode|#)\s*\d+\s*[-:]", low):
        score -= 6.0
        notes.append("Avoid leading with episode number; put the hook first.")
    if episode_number is not None and f"{episode_number}" in clean[:8]:
        notes.append("Episode number occupies prime mobile truncation space.")

    letters = [ch for ch in clean if ch.isalpha()]
    upper_ratio = sum(1 for ch in letters if ch.isupper()) / max(1, len(letters))
    if len(letters) >= 8 and upper_ratio > 0.7:
        score -= 12.0
        notes.append("Excessive ALL-CAPS reduces trust and readability.")
    if any(phrase in low for phrase in CLICKBAIT_PHRASES):
        score -= 15.0
        notes.append("Contains clickbait phrasing; prefer concrete specifics.")
    if clean.count("!") > 1:
        score -= 5.0
        notes.append("Trim repeated exclamation marks.")

    final_score = max(0, min(100, int(round(score))))
    grade = "A" if final_score >= 85 else ("B" if final_score >= 70 else ("C" if final_score >= 55 else "D"))
    return {
        "title": clean,
        "char_length": char_len,
        "visual_length": _visual_len(clean),
        "score": final_score,
        "grade": grade,
        "matched_keywords": matched_kw,
        "front_loaded_keyword": front_loaded,
        "truncation_preview": truncation,
        "notes": notes,
    }


def compare_title_variants(
    titles: list[str],
    target_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Score and rank multiple candidate titles side-by-side."""
    if not titles:
        raise ValueError("titles must be a non-empty list.")
    scored = [score_episode_title(t, target_keywords=target_keywords) for t in titles]
    scored.sort(key=lambda item: item["score"], reverse=True)
    return {
        "variant_count": len(scored),
        "winner": scored[0]["title"],
        "winner_score": scored[0]["score"],
        "ranked": scored,
    }


def audit_chapter_names(
    chapters: list[dict[str, Any]],
    total_duration_sec: float | None = None,
    max_title_chars: int = 48,
) -> dict[str, Any]:
    """Audit chapter names for vagueness, duplicates, length, and pacing balance."""
    if not chapters:
        raise ValueError("chapters must be a non-empty list.")
    ordered = sorted(chapters, key=lambda c: float(c.get("start_sec", 0.0)))
    issues: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    durations: list[float] = []

    for idx, ch in enumerate(ordered, start=1):
        name = str(ch.get("title", "")).strip()
        start = float(ch.get("start_sec", 0.0))
        if not name:
            issues.append({"chapter": idx, "severity": "error", "code": "empty_chapter_title", "detail": f"start={start}s"})
            continue
        low = name.lower()
        if low in VAGUE_CHAPTERS:
            issues.append({"chapter": idx, "severity": "warning", "code": "vague_chapter_title", "detail": name})
        if low in seen_titles:
            issues.append({"chapter": idx, "severity": "warning", "code": "duplicate_chapter_title", "detail": name})
        seen_titles.add(low)
        if len(name) > max_title_chars:
            issues.append({"chapter": idx, "severity": "warning", "code": "chapter_title_long", "detail": f"len={len(name)}"})

        if idx < len(ordered):
            dur = float(ordered[idx].get("start_sec", start)) - start
        elif total_duration_sec is not None:
            dur = float(total_duration_sec) - start
        else:
            dur = 0.0
        if dur > 0.0:
            durations.append(dur)
            if dur < 30.0:
                issues.append({"chapter": idx, "severity": "warning", "code": "chapter_very_short", "detail": f"{dur:.0f}s"})
            elif dur > 1200.0:
                issues.append({"chapter": idx, "severity": "info", "code": "chapter_very_long", "detail": f"{dur:.0f}s"})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "chapter_count": len(ordered),
        "avg_chapter_sec": round(sum(durations) / len(durations), 1) if durations else 0.0,
        "error_count": err_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": err_count == 0,
        "issues": issues,
    }


def build_social_promo_copy(
    title: str,
    summary: str,
    episode_url: str = "https://example.org/episode",
    keywords: list[str] | None = None,
    guest: str = "",
    short_limit: int = 240,
) -> dict[str, Any]:
    """Build short social post, newsletter teaser, and hashtags for an episode."""
    clean_title = title.strip()
    clean_sum = re.sub(r"\s+", " ", summary.strip())
    kw_list = [k.strip() for k in (keywords or []) if k.strip()]
    tags = ["#" + re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]", "", k) for k in kw_list[:5]]
    tag_line = " ".join(t for t in tags if len(t) > 1)
    guest_line = f" with {guest.strip()}" if guest.strip() else ""

    header = f"New episode{guest_line}: {clean_title}"
    footer = f"{episode_url}" + (f" {tag_line}" if tag_line else "")
    avail = max(40, int(short_limit) - len(header) - len(footer) - 4)
    teaser = clean_sum if len(clean_sum) <= avail else clean_sum[: avail - 3].rsplit(" ", 1)[0] + "..."
    short_post = f"{header}\n{teaser}\n{footer}"

    newsletter_blurb = (
        f"### {clean_title}\n"
        f"{'Featuring ' + guest.strip() + '. ' if guest.strip() else ''}"
        f"{clean_sum}\n\n"
        f"Listen now: {episode_url}"
    )

    return {
        "short_post": short_post,
        "short_post_len": len(short_post),
        "newsletter_blurb": newsletter_blurb,
        "hashtags": tags,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for episode-seo-titles."""
    args = arguments or {}
    if name == "score_episode_title":
        return score_episode_title(**args)
    if name == "compare_title_variants":
        return compare_title_variants(**args)
    if name == "audit_chapter_names":
        return audit_chapter_names(**args)
    if name == "build_social_promo_copy":
        return build_social_promo_copy(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Episode Title, Hook & Chapter Lab CLI")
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
