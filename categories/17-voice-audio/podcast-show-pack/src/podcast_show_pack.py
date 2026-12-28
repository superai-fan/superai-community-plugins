"""Podcast Show Notes, Timestamps & SEO Pack using pure Python stdlib."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-podcast-show-pack"

EN_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "you", "your", "are", "was",
    "were", "have", "has", "had", "not", "but", "from", "into", "about", "what",
    "when", "where", "which", "will", "would", "can", "could", "should", "just",
    "like", "they", "them", "their", "our", "out", "all", "also", "very", "more",
    "some", "than", "then", "here", "there", "been", "being", "its", "one", "two",
    "how", "why", "who", "his", "her", "she", "him", "going", "really", "think",
    "know", "mean", "well", "yeah", "okay", "right",
}

ZH_STOPWORDS = {
    "我们", "你们", "他们", "这个", "那个", "然后", "就是", "可以", "因为", "所以",
    "如果", "但是", "还是", "以及", "一个", "一些", "进行", "通过", "关于", "已经",
    "非常", "比较", "可能", "应该", "需要", "觉得", "时候", "今天", "大家",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_show_pack",
        "description": "Compile a podcast transcript, chapters, and links into Markdown/HTML show notes and SEO metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "transcript": {"type": "string"},
                "episode_number": {"type": "integer"},
                "guests": {"type": "array", "items": {"type": "string"}},
                "chapters": {"type": "array", "items": {"type": "object"}},
                "links": {"type": "array", "items": {"type": "object"}},
                "max_quotes": {"type": "integer", "default": 4},
                "max_keywords": {"type": "integer", "default": 8},
            },
            "required": ["title", "transcript"],
        },
    },
    {
        "name": "extract_pull_quotes",
        "description": "Extract high-signal timestamped pull-quotes from a podcast transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "max_quotes": {"type": "integer", "default": 4},
                "min_chars": {"type": "integer", "default": 28},
                "max_chars": {"type": "integer", "default": 180},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "extract_seo_keywords",
        "description": "Extract top bilingual SEO keyword tags and meta description from episode text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "max_keywords": {"type": "integer", "default": 8},
            },
            "required": ["text"],
        },
    },
    {
        "name": "format_link_cards",
        "description": "Validate and format podcast reference links into Markdown and HTML link cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "links": {"type": "array", "items": {"type": "object"}},
                "require_https": {"type": "boolean", "default": True},
            },
            "required": ["links"],
        },
    },
]


def _parse_ts_sec(raw: str) -> int:
    parts = raw.strip().replace(",", ".").split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(float(parts[2]))
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(float(parts[1]))
    return int(float(raw))


def _format_ts(seconds: int) -> str:
    safe = max(0, int(seconds))
    h, rem = divmod(safe, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _parse_transcript_lines(transcript: str) -> list[dict[str, Any]]:
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string.")
    ts_pat = r"^\s*\[?(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?)\]?\s*(?:[-|]\s*)?(?:([^:\uff1a\n]{1,30})\s*[:\uff1a]\s*)?(.+)$"
    entries: list[dict[str, Any]] = []
    for raw in transcript.splitlines():
        line = raw.strip()
        if not line:
            continue
        hit = re.match(ts_pat, line)
        if hit:
            sec = _parse_ts_sec(hit.group(1))
            entries.append(
                {
                    "start_sec": sec,
                    "timestamp": _format_ts(sec),
                    "speaker": (hit.group(2) or "Speaker").strip(),
                    "text": hit.group(3).strip(),
                }
            )
        else:
            sp_hit = re.match(r"^\s*([^:\uff1a\n]{1,28})\s*[:\uff1a]\s*(.+)$", line)
            if sp_hit:
                entries.append(
                    {
                        "start_sec": entries[-1]["start_sec"] if entries else 0,
                        "timestamp": entries[-1]["timestamp"] if entries else "00:00",
                        "speaker": sp_hit.group(1).strip(),
                        "text": sp_hit.group(2).strip(),
                    }
                )
            else:
                entries.append(
                    {
                        "start_sec": entries[-1]["start_sec"] if entries else 0,
                        "timestamp": entries[-1]["timestamp"] if entries else "00:00",
                        "speaker": "Speaker",
                        "text": line,
                    }
                )
    return entries


def extract_seo_keywords(text: str, max_keywords: int = 8) -> dict[str, Any]:
    """Extract ranked bilingual keywords, hashtag suggestions, and a concise meta description."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    tokens: list[str] = []
    for w in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", text):
        low = w.lower()
        if low not in EN_STOPWORDS and not low.isdigit():
            tokens.append(low)
    for seg in re.findall(r"[\u4e00-\u9fff]{2,4}", text):
        if seg not in ZH_STOPWORDS:
            tokens.append(seg)

    counts = Counter(tokens)
    total = max(1, sum(counts.values()))
    ranked = [
        {"keyword": kw, "count": cnt, "score": round(cnt * (1.0 + math.log(1.0 + len(kw))) / total * 10.0, 3)}
        for kw, cnt in counts.most_common(max(1, max_keywords * 2))
    ]
    ranked.sort(key=lambda x: (x["score"], x["count"]), reverse=True)
    top = ranked[: max(1, int(max_keywords))]
    hashtags = ["#" + re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]", "", item["keyword"]) for item in top]
    clean_flat = re.sub(r"\[?\d{1,2}:\d{2}(?::\d{2})?\]?", "", text)
    clean_flat = re.sub(r"\s+", " ", clean_flat).strip()
    meta_desc = clean_flat[:155].rsplit(" ", 1)[0] + "..." if len(clean_flat) > 158 else clean_flat
    return {
        "keyword_count": len(top),
        "keywords": top,
        "hashtags": hashtags,
        "meta_description": meta_desc,
    }


def extract_pull_quotes(
    transcript: str,
    max_quotes: int = 4,
    min_chars: int = 28,
    max_chars: int = 180,
) -> dict[str, Any]:
    """Select concise, insightful timestamped pull-quotes from a podcast transcript."""
    entries = _parse_transcript_lines(transcript)
    signal_terms = (
        "important", "lesson", "key", "secret", "always", "never", "best",
        "because", "means", "better", "matter", "matters", "save", "saves",
        "核心", "关键", "最重要", "本质", "经验", "建议", "意味着", "所以", "一定",
    )
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in entries:
        sentences = re.split(r"(?<=[.!?。！？])\s*", entry["text"])
        for sent in sentences:
            s = sent.strip()
            if len(s) < min_chars or len(s) > max_chars:
                continue
            key = s.lower()
            if key in seen:
                continue
            seen.add(key)
            low = s.lower()
            score = 1.0
            if 45 <= len(s) <= 130:
                score += 1.5
            for term in signal_terms:
                if term in low:
                    score += 1.2
            if re.search(r"\d+%|\d+x|\d+\s*(?:ms|sec|hours|倍|分钟)", low):
                score += 1.0
            if s.endswith(("!", "！")):
                score += 0.4
            candidates.append(
                {
                    "timestamp": entry["timestamp"],
                    "start_sec": entry["start_sec"],
                    "speaker": entry["speaker"],
                    "quote": s,
                    "score": round(score, 2),
                }
            )
    candidates.sort(key=lambda q: q["score"], reverse=True)
    selected = candidates[: max(1, int(max_quotes))]
    selected.sort(key=lambda q: q["start_sec"])
    return {"quote_count": len(selected), "quotes": selected}


def format_link_cards(links: list[dict[str, Any]], require_https: bool = True) -> dict[str, Any]:
    """Validate reference links and format them as Markdown and zero-CDN HTML cards."""
    cards: list[dict[str, str]] = []
    warnings: list[str] = []
    md_rows: list[str] = []
    html_rows: list[str] = []

    for idx, item in enumerate(links, start=1):
        url = str(item.get("url", "")).strip()
        title = str(item.get("title", "")).strip() or f"Reference {idx}"
        desc = str(item.get("description", "")).strip()
        if not url:
            warnings.append(f"Link {idx}: missing URL.")
            continue
        if not url.lower().startswith(("https://", "http://")):
            warnings.append(f"Link {idx}: unsupported URL scheme ({url}).")
            continue
        if require_https and url.lower().startswith("http://"):
            warnings.append(f"Link {idx}: insecure HTTP link ({url}).")
        cards.append({"title": title, "url": url, "description": desc})
        md_rows.append(f"- [{title}]({url})" + (f" — {desc}" if desc else ""))
        safe_url = html.escape(url, quote=True)
        safe_title = html.escape(title)
        safe_desc = f"<p>{html.escape(desc)}</p>" if desc else ""
        html_rows.append(
            f'<article class="link-card"><a href="{safe_url}">{safe_title}</a>{safe_desc}</article>'
        )

    return {
        "card_count": len(cards),
        "warning_count": len(warnings),
        "warnings": warnings,
        "cards": cards,
        "markdown": "\n".join(md_rows),
        "html": "\n".join(html_rows),
    }


def _build_chapters(entries: list[dict[str, Any]], explicit: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if explicit:
        out: list[dict[str, Any]] = []
        for ch in explicit:
            start_raw = ch.get("start_sec")
            if start_raw is not None:
                sec = int(start_raw)
                ts = _format_ts(sec)
            else:
                ts_raw = str(ch.get("timestamp", "00:00"))
                sec = _parse_ts_sec(ts_raw)
                ts = _format_ts(sec)
            out.append({"start_sec": sec, "timestamp": ts, "title": str(ch.get("title", "Section")).strip()})
        out.sort(key=lambda c: c["start_sec"])
        return out

    auto: list[dict[str, Any]] = []
    last_sec = -120
    for entry in entries:
        if entry["start_sec"] - last_sec >= 90 or not auto:
            label = entry["text"][:48].rstrip(" ,;.")
            auto.append({"start_sec": entry["start_sec"], "timestamp": entry["timestamp"], "title": label})
            last_sec = entry["start_sec"]
    return auto


def build_show_pack(
    title: str,
    transcript: str,
    episode_number: int | None = None,
    guests: list[str] | None = None,
    chapters: list[dict[str, Any]] | None = None,
    links: list[dict[str, Any]] | None = None,
    max_quotes: int = 4,
    max_keywords: int = 8,
) -> dict[str, Any]:
    """Assemble complete podcast show notes, timestamps, quotes, SEO tags, and link cards."""
    entries = _parse_transcript_lines(transcript)
    chapter_list = _build_chapters(entries, chapters)
    quotes_res = extract_pull_quotes(transcript, max_quotes=max_quotes)
    full_text = title + " " + " ".join(e["text"] for e in entries)
    seo_res = extract_seo_keywords(full_text, max_keywords=max_keywords)
    link_res = format_link_cards(links or [])

    heading = f"Episode {episode_number}: {title}" if episode_number is not None else title
    md_lines = [f"# {heading}", ""]
    if guests:
        md_lines.append(f"**Guests:** {', '.join(guests)}")
        md_lines.append("")
    md_lines.append("## Summary")
    md_lines.append(seo_res["meta_description"])
    md_lines.append("")
    md_lines.append("## Timestamps")
    for ch in chapter_list:
        md_lines.append(f"- `{ch['timestamp']}` {ch['title']}")
    md_lines.append("")
    if quotes_res["quotes"]:
        md_lines.append("## Highlight Quotes")
        for q in quotes_res["quotes"]:
            md_lines.append(f"> \"{q['quote']}\" — **{q['speaker']}** (`{q['timestamp']}`)")
        md_lines.append("")
    if link_res["markdown"]:
        md_lines.append("## Links & Resources")
        md_lines.append(link_res["markdown"])
        md_lines.append("")
    md_lines.append("## Tags")
    md_lines.append(" ".join(seo_res["hashtags"]))
    markdown = "\n".join(md_lines).strip() + "\n"

    html_parts = [
        f"<section class=\"show-pack\"><h1>{html.escape(heading)}</h1>",
        f"<p class=\"summary\">{html.escape(seo_res['meta_description'])}</p>",
        "<h2>Timestamps</h2><ul>"
        + "".join(f"<li><code>{c['timestamp']}</code> {html.escape(c['title'])}</li>" for c in chapter_list)
        + "</ul>",
    ]
    if quotes_res["quotes"]:
        html_parts.append(
            "<h2>Highlight Quotes</h2>"
            + "".join(
                f"<blockquote>\"{html.escape(q['quote'])}\" <cite>— {html.escape(q['speaker'])} ({q['timestamp']})</cite></blockquote>"
                for q in quotes_res["quotes"]
            )
        )
    if link_res["html"]:
        html_parts.append(f"<h2>Links</h2>{link_res['html']}")
    html_parts.append(f"<p class=\"tags\">{html.escape(' '.join(seo_res['hashtags']))}</p></section>")

    return {
        "heading": heading,
        "chapter_count": len(chapter_list),
        "chapters": chapter_list,
        "quotes": quotes_res["quotes"],
        "seo": seo_res,
        "links": link_res["cards"],
        "link_warnings": link_res["warnings"],
        "markdown": markdown,
        "html": "\n".join(html_parts),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for podcast-show-pack."""
    args = arguments or {}
    if name == "build_show_pack":
        return build_show_pack(**args)
    if name == "extract_pull_quotes":
        return extract_pull_quotes(**args)
    if name == "extract_seo_keywords":
        return extract_seo_keywords(**args)
    if name == "format_link_cards":
        return format_link_cards(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Show Notes, Timestamps & SEO Pack CLI")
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
