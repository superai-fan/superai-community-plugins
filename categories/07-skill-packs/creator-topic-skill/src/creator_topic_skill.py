"""Pure-Python stdlib engine for the SuperAI Creator Topic & Calendar Skill."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-creator-topic-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_topic_matrix",
        "description": "Generate a content topic matrix crossing pillars with editorial angles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "niche": {"type": "string"},
                "pillars": {"type": "array", "items": {"type": "string"}},
                "audience": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"]},
                "angles": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["niche", "pillars"],
        },
    },
    {
        "name": "score_headline",
        "description": "Score a creator headline/hook (0-100) for specificity, curiosity, clarity, and clickbait hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headline": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh", "auto"]},
            },
            "required": ["headline"],
        },
    },
    {
        "name": "build_content_calendar",
        "description": "Build a weekly or N-day content calendar balancing pillars, platforms, and formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topics": {"type": "array", "items": {"type": "string"}},
                "platforms": {"type": "array", "items": {"type": "string"}},
                "days": {"type": "integer"},
                "start_day": {"type": "string"},
            },
            "required": ["topics"],
        },
    },
    {
        "name": "adapt_platform_format",
        "description": "Adapt a core post draft to platform-specific length, structure, hashtag, and CTA norms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
                "platform": {
                    "type": "string",
                    "enum": ["xiaohongshu", "zhihu", "douyin", "wechat", "bilibili", "youtube", "x", "linkedin"],
                },
                "hashtags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "body", "platform"],
        },
    },
]

_DEFAULT_ANGLES = ("tutorial", "contrarian", "case_study", "listicle", "story", "teardown")
_ANGLE_TEMPLATES_EN = {
    "tutorial": "How to master {pillar} in {niche} (step-by-step for {audience})",
    "contrarian": "Why common {pillar} advice in {niche} fails {audience}",
    "case_study": "Real {pillar} breakdown: what worked in {niche}",
    "listicle": "5 practical {pillar} tactics every {audience} can use today",
    "story": "The biggest {pillar} mistake I made in {niche} — and the fix",
    "teardown": "Before & after teardown: upgrading {pillar} inside {niche}",
}
_ANGLE_TEMPLATES_ZH = {
    "tutorial": "{audience}必看：从 0 到 1 做好{niche}里的{pillar}",
    "contrarian": "别再迷信常规做法！聊聊{niche}中{pillar}的常见误区",
    "case_study": "实战复盘：一个真正跑通的{niche}{pillar}案例",
    "listicle": "收藏级清单：提升{pillar}效率的 5 个关键动作",
    "story": "踩坑记录：我在{niche}做{pillar}时交过的学费与转折",
    "teardown": "对比拆解：普通 vs 高阶{pillar}，差别就在这 3 点",
}

_PLATFORM_SPECS: dict[str, dict[str, Any]] = {
    "xiaohongshu": {"max_chars": 1000, "max_hashtags": 6, "format": "visual_note", "cta": "收藏备查，评论区说说你最常卡在哪一步"},
    "zhihu": {"max_chars": 4000, "max_hashtags": 3, "format": "long_answer", "cta": "如果对你有帮助，欢迎点赞收藏并补充你的经验"},
    "douyin": {"max_chars": 300, "max_hashtags": 4, "format": "short_video_script", "cta": "关注我，下一期继续拆解实操模板"},
    "wechat": {"max_chars": 5000, "max_hashtags": 0, "format": "deep_article", "cta": "欢迎点个“在看”或转发给需要的朋友"},
    "bilibili": {"max_chars": 2500, "max_hashtags": 5, "format": "video_outline", "cta": "一键三连支持一下，弹幕扣“模板”看更多案例"},
    "youtube": {"max_chars": 2000, "max_hashtags": 3, "format": "video_script", "cta": "Subscribe and comment which topic to break down next."},
    "x": {"max_chars": 280, "max_hashtags": 2, "format": "micro_post", "cta": "Reply with your take or bookmark this."},
    "linkedin": {"max_chars": 1300, "max_hashtags": 3, "format": "professional_post", "cta": "What has worked best for your team? Let's discuss below."},
}

_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_FORMATS = ("carousel", "short_video", "thread", "deep_post", "checklist")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_NUM_RE = re.compile(r"\d+")
_CURIOSITY_RE = re.compile(
    r"\b(?:how|why|mistake|secret|before|after|vs\.?|stop|actually|without)\b|\?|？|为什么|如何|千万别|避坑|拆解|复盘|对比|原来",
    re.IGNORECASE,
)
_VALUE_RE = re.compile(
    r"\b(?:guide|template|checklist|tips|steps|framework|save|cut|boost|beginners?|creators?|teams?)\b|清单|模板|指南|教程|干货|效率|新手|提效|避坑",
    re.IGNORECASE,
)
_CLICKBAIT_RE = re.compile(r"震惊|不转不是|吓哭了|一夜暴富|[!！]{2,}|\bshocking\b|\bmind\s+blown\b|\byou\s+won't\s+believe\b", re.IGNORECASE)


def generate_topic_matrix(
    niche: str,
    pillars: list[str],
    audience: str = "",
    language: str = "en",
    angles: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a structured topic matrix crossing pillars and angles."""
    clean_niche = str(niche).strip()
    if not clean_niche:
        raise ValueError("niche must be a non-empty string")
    if not isinstance(pillars, list) or not pillars:
        raise ValueError("pillars must be a non-empty list")
    clean_pillars = [str(p).strip() for p in pillars if str(p).strip()]
    if not clean_pillars:
        raise ValueError("pillars must contain at least one non-empty string")

    lang = str(language).strip().lower()
    if lang not in {"en", "zh"}:
        raise ValueError("language must be 'en' or 'zh'")
    target = str(audience).strip() or ("新手创作者" if lang == "zh" else "creators")
    templates = _ANGLE_TEMPLATES_ZH if lang == "zh" else _ANGLE_TEMPLATES_EN

    if angles:
        chosen_angles = [str(a).strip().lower() for a in angles if str(a).strip()]
    else:
        chosen_angles = list(_DEFAULT_ANGLES)

    topics: list[dict[str, Any]] = []
    for pillar in clean_pillars:
        for angle in chosen_angles:
            tpl = templates.get(
                angle,
                "{pillar} ({angle}) in {niche} for {audience}",
            )
            title = tpl.format(pillar=pillar, niche=clean_niche, audience=target, angle=angle)
            topics.append({
                "id": f"TOP-{len(topics) + 1:02d}",
                "pillar": pillar,
                "angle": angle,
                "title": title,
            })

    return {
        "niche": clean_niche,
        "audience": target,
        "language": lang,
        "pillars": clean_pillars,
        "angles": chosen_angles,
        "topic_count": len(topics),
        "topics": topics,
    }


def score_headline(headline: str, language: str = "auto") -> dict[str, Any]:
    """Score a creator headline/hook on a 0-100 scale."""
    raw = str(headline).strip()
    if not raw:
        raise ValueError("headline must be a non-empty string")
    lang = str(language).strip().lower()
    if lang not in {"en", "zh", "auto"}:
        raise ValueError("language must be 'en', 'zh', or 'auto'")
    if lang == "auto":
        lang = "zh" if _CJK_RE.search(raw) else "en"

    length = len(raw)
    tips: list[str] = []

    low, high = (12, 34) if lang == "zh" else (30, 85)
    if low <= length <= high:
        length_score = 20
    elif length < low:
        length_score = max(6, int(20 * (length / low)))
        tips.append(f"Headline is brief ({length} chars); aim for {low}-{high}.")
    else:
        length_score = max(6, 20 - min(14, (length - high) // 3))
        tips.append(f"Headline may truncate ({length} chars); keep within {low}-{high}.")

    num_hits = _NUM_RE.findall(raw)
    spec_score = 25 if num_hits else 10
    if not num_hits:
        tips.append("Add a specific number, timeframe, or measurable outcome.")

    cur_hits = _CURIOSITY_RE.findall(raw)
    cur_score = 25 if cur_hits else 9
    if not cur_hits:
        tips.append("Add curiosity or contrast (e.g., How/Why, Before vs After / 复盘/避坑).")

    val_hits = _VALUE_RE.findall(raw)
    val_score = 20 if val_hits else 8
    if not val_hits:
        tips.append("Clarify reader payoff (template, guide, checklist / 清单、模板、干货).")

    cb_hits = _CLICKBAIT_RE.findall(raw)
    hygiene_score = 10 if not cb_hits else max(0, 10 - 6 * len(cb_hits))
    if cb_hits:
        tips.append("Tone down clickbait phrases or excessive exclamation marks.")

    total = length_score + spec_score + cur_score + val_score + hygiene_score
    tier = "A" if total >= 85 else "B" if total >= 70 else "C" if total >= 50 else "D"
    return {
        "headline": raw,
        "language": lang,
        "length": length,
        "score": total,
        "tier": tier,
        "breakdown": {
            "length": length_score,
            "specificity": spec_score,
            "curiosity": cur_score,
            "value_clarity": val_score,
            "hygiene": hygiene_score,
        },
        "tips": tips,
    }


def build_content_calendar(
    topics: list[str],
    platforms: list[str] | None = None,
    days: int = 7,
    start_day: str = "Mon",
) -> dict[str, Any]:
    """Build a multi-day publishing calendar across topics and platforms."""
    if not isinstance(topics, list) or not topics:
        raise ValueError("topics must be a non-empty list")
    clean_topics = [str(t).strip() for t in topics if str(t).strip()]
    if not clean_topics:
        raise ValueError("topics must contain non-empty strings")
    n_days = int(days)
    if not (1 <= n_days <= 30):
        raise ValueError("days must be between 1 and 30")

    plat_list = [str(p).strip().lower() for p in (platforms or ["xiaohongshu", "zhihu", "x"]) if str(p).strip()]
    if not plat_list:
        plat_list = ["xiaohongshu"]

    start_idx = _WEEKDAYS.index(start_day) if start_day in _WEEKDAYS else 0
    entries: list[dict[str, Any]] = []
    for i in range(n_days):
        day_label = _WEEKDAYS[(start_idx + i) % 7]
        plat = plat_list[i % len(plat_list)]
        fmt = _FORMATS[i % len(_FORMATS)]
        topic = clean_topics[i % len(clean_topics)]
        spec = _PLATFORM_SPECS.get(plat, {"cta": "Share your thoughts below."})
        entries.append({
            "slot": i + 1,
            "day": day_label,
            "platform": plat,
            "format": fmt,
            "topic": topic,
            "window": "12:00" if i % 2 == 0 else "19:30",
            "cta": spec["cta"],
            "status": "planned",
        })

    return {
        "days": n_days,
        "platforms": plat_list,
        "entry_count": len(entries),
        "calendar": entries,
    }


def adapt_platform_format(
    title: str,
    body: str,
    platform: str,
    hashtags: list[str] | None = None,
) -> dict[str, Any]:
    """Adapt a core post draft to platform-specific constraints and conventions."""
    clean_title = str(title).strip()
    clean_body = str(body).strip()
    plat = str(platform).strip().lower()
    if not clean_title or not clean_body:
        raise ValueError("title and body must be non-empty strings")
    if plat not in _PLATFORM_SPECS:
        raise ValueError(f"Unsupported platform '{plat}'; choose from {sorted(_PLATFORM_SPECS)}")

    spec = _PLATFORM_SPECS[plat]
    tags_raw = [str(t).strip().lstrip("#") for t in (hashtags or []) if str(t).strip()]
    selected_tags = [f"#{t}" for t in tags_raw[: spec["max_hashtags"]]]
    cta = spec["cta"]

    if plat == "x":
        combined = f"{clean_title}: {clean_body}"
        suffix = f" {' '.join(selected_tags)}" if selected_tags else ""
        budget = spec["max_chars"] - len(suffix)
        truncated = len(combined) > budget
        content = (combined[: max(0, budget - 1)].rstrip() + "…" if truncated else combined) + suffix
    elif plat == "xiaohongshu":
        bullets = [s.strip() for s in re.split(r"[.。!！\n]+", clean_body) if s.strip()]
        formatted_body = "\n".join(f"- {b}" for b in bullets)
        parts = [f"【{clean_title}】", "", formatted_body, "", cta]
        if selected_tags:
            parts.append(" ".join(selected_tags))
        content = "\n".join(parts)
        truncated = len(content) > spec["max_chars"]
        if truncated:
            content = content[: spec["max_chars"] - 1] + "…"
    else:
        parts = [f"# {clean_title}" if plat in {"zhihu", "wechat"} else clean_title, "", clean_body, "", cta]
        if selected_tags:
            parts.append(" ".join(selected_tags))
        content = "\n".join(parts)
        truncated = len(content) > spec["max_chars"]
        if truncated:
            content = content[: spec["max_chars"] - 1] + "…"

    return {
        "platform": plat,
        "format": spec["format"],
        "max_chars": spec["max_chars"],
        "char_count": len(content),
        "truncated": truncated,
        "hashtags_used": selected_tags,
        "adapted_content": content,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH tool calls with a uniform response envelope."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "generate_topic_matrix":
            return {
                "ok": True,
                "result": generate_topic_matrix(
                    niche=args["niche"],
                    pillars=args["pillars"],
                    audience=args.get("audience", ""),
                    language=args.get("language", "en"),
                    angles=args.get("angles"),
                ),
            }
        if tool_name == "score_headline":
            return {
                "ok": True,
                "result": score_headline(
                    headline=args["headline"],
                    language=args.get("language", "auto"),
                ),
            }
        if tool_name == "build_content_calendar":
            return {
                "ok": True,
                "result": build_content_calendar(
                    topics=args["topics"],
                    platforms=args.get("platforms"),
                    days=args.get("days", 7),
                    start_day=args.get("start_day", "Mon"),
                ),
            }
        if tool_name == "adapt_platform_format":
            return {
                "ok": True,
                "result": adapt_platform_format(
                    title=args["title"],
                    body=args["body"],
                    platform=args["platform"],
                    hashtags=args.get("hashtags"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI Creator Topic & Calendar Skill CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1

    response = handle_tool(parsed.tool, arguments)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
