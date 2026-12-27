"""Release Announcement & Multi-Channel Broadcast Builder.

Pure Python 3.12 standard-library module for parsing release notes into
executive, developer, and end-user digests, splitting long announcements to
respect channel character limits, and building rollout CTA broadcast cards.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-changelog-broadcast"
DEFAULT_RELEASE_URL = "https://status.example.test/releases"
DEFAULT_DOCS_URL = "https://docs.example.com/changelog"

CATEGORY_ORDER = ("breaking", "security", "feature", "improvement", "fix", "deprecation", "docs")

CATEGORY_ALIASES: dict[str, tuple[str, ...]] = {
    "breaking": ("breaking", "breaking changes", "incompatible", "破坏性变更", "重大变更"),
    "security": ("security", "cve", "vulnerability", "安全", "安全修复"),
    "feature": ("added", "features", "feature", "new", "feat", "新增", "新功能"),
    "improvement": ("changed", "improved", "improvement", "performance", "perf", "优化", "改进"),
    "fix": ("fixed", "fix", "bugfix", "bugfixes", "bugs", "修复"),
    "deprecation": ("deprecated", "deprecation", "removed", "废弃", "移除"),
    "docs": ("docs", "documentation", "chore", "文档", "维护"),
}

CATEGORY_LABELS: dict[str, str] = {
    "breaking": "Breaking Changes",
    "security": "Security Updates",
    "feature": "New Features",
    "improvement": "Improvements",
    "fix": "Bug Fixes",
    "deprecation": "Deprecations",
    "docs": "Documentation",
}

CHANNEL_LIMITS: dict[str, int] = {
    "short_post": 280,
    "mobile_push": 160,
    "chat_card": 1800,
    "team_feed": 3000,
    "email_digest": 12000,
    "status_page": 2000,
}

ROLLOUT_STAGE_LABELS: dict[str, str] = {
    "canary": "Canary (5%)",
    "beta": "Beta Wave (25%)",
    "partial": "Partial Rollout (50%)",
    "ga": "General Availability (100%)",
    "rollback": "Rollback Notice",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_release_notes",
        "description": "Parse Markdown or structured release notes into categorized entries with scope, PR/ticket refs, and impact flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string", "default": "v1.0.0"},
                "markdown": {"type": "string", "default": ""},
                "entries": {"type": "array", "items": {"type": "object"}, "default": []},
            },
        },
    },
    {
        "name": "build_audience_digests",
        "description": "Compile release notes into tailored executive, developer, and end-user announcement digests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "string"},
                "version": {"type": "string"},
                "release_date": {"type": "string", "default": "2026-06-20"},
                "markdown": {"type": "string", "default": ""},
                "entries": {"type": "array", "items": {"type": "object"}, "default": []},
                "release_url": {"type": "string", "default": DEFAULT_RELEASE_URL},
                "docs_url": {"type": "string", "default": DEFAULT_DOCS_URL},
            },
            "required": ["product", "version"],
        },
    },
    {
        "name": "split_for_channel",
        "description": "Split a broadcast message into ordered chunks that respect a target platform character limit without breaking lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "channel": {"type": "string", "enum": list(CHANNEL_LIMITS.keys()), "default": "chat_card"},
                "max_chars": {"type": "integer", "minimum": 40},
                "include_part_markers": {"type": "boolean", "default": True},
            },
            "required": ["text"],
        },
    },
    {
        "name": "build_rollout_cta_cards",
        "description": "Generate multi-channel rollout announcement CTA cards with safe RFC 2606 links and rollback readiness notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "string"},
                "version": {"type": "string"},
                "stage": {"type": "string", "enum": list(ROLLOUT_STAGE_LABELS.keys()), "default": "ga"},
                "summary": {"type": "string", "default": ""},
                "markdown": {"type": "string", "default": ""},
                "entries": {"type": "array", "items": {"type": "object"}, "default": []},
                "rollout_pct": {"type": "integer", "minimum": 0, "maximum": 100, "default": 100},
                "release_url": {"type": "string", "default": DEFAULT_RELEASE_URL},
                "docs_url": {"type": "string", "default": DEFAULT_DOCS_URL},
                "channels": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(CHANNEL_LIMITS.keys())},
                },
            },
            "required": ["product", "version"],
        },
    },
]


def _validate_url(raw: str, fallback: str) -> str:
    candidate = str(raw or fallback).strip()
    lowered = candidate.lower()
    if not (lowered.startswith("https://") or lowered.startswith("http://")):
        raise ValueError(f"Unsupported URL scheme: {raw!r}; only https:// or http:// allowed")
    return candidate


def _resolve_category(raw: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff ]+", "", raw.strip().lower()).strip()
    for canonical, aliases in CATEGORY_ALIASES.items():
        if cleaned in aliases or any(cleaned.startswith(alias) for alias in aliases):
            return canonical
    return "improvement"


def _extract_refs(text: str) -> list[str]:
    tickets = re.findall(r"\b([A-Z]{2,8}-\d{1,6})\b", text)
    prs = [f"#{num}" for num in re.findall(r"(?<!\w)#(\d{1,6})\b", text)]
    seen: list[str] = []
    for ref in tickets + prs:
        if ref not in seen:
            seen.append(ref)
    return seen


def _infer_entry_category(text: str, heading_cat: str | None) -> tuple[str, bool]:
    lowered = text.lower()
    prefix_match = re.match(r"^(feat|fix|perf|docs|chore|refactor|sec|breaking)(\([^)]+\))?!?\s*:\s*", lowered)
    is_breaking = "breaking" in lowered or (prefix_match is not None and "!" in text[: prefix_match.end()])
    if is_breaking:
        return "breaking", True
    if prefix_match:
        key = prefix_match.group(1)
        mapping = {
            "feat": "feature",
            "fix": "fix",
            "perf": "improvement",
            "docs": "docs",
            "chore": "docs",
            "refactor": "improvement",
            "sec": "security",
            "breaking": "breaking",
        }
        return mapping.get(key, heading_cat or "improvement"), False
    if heading_cat:
        return heading_cat, heading_cat == "breaking"
    if any(word in lowered for word in ("cve-", "security", "vulnerability", "安全漏洞")):
        return "security", False
    if any(word in lowered for word in ("deprecat", "废弃", "removed")):
        return "deprecation", False
    if any(word in lowered for word in ("fix", "bug", "crash", "error", "修复")):
        return "fix", False
    if any(word in lowered for word in ("add", "new", "support", "introduce", "launch", "新增")):
        return "feature", False
    return "improvement", False


def _extract_scope(text: str) -> str:
    match = re.match(r"^[a-zA-Z]+\(([^)]+)\)!?\s*:\s*", text.strip())
    if match:
        return match.group(1).strip()
    colon_match = re.match(r"^\[([^\]]+)\]\s+", text.strip())
    if colon_match:
        return colon_match.group(1).strip()
    return "general"


def parse_release_notes(
    version: str = "v1.0.0",
    markdown: str = "",
    entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Parse Markdown or structured release notes into categorized entries."""
    ver = str(version or "v1.0.0").strip()
    normalized: list[dict[str, Any]] = []

    if entries:
        for idx, item in enumerate(entries):
            if not isinstance(item, dict):
                raise ValueError(f"entries[{idx}] must be an object")
            text = str(item.get("text", item.get("summary", item.get("title", "")))).strip()
            if not text:
                continue
            explicit_cat = item.get("category")
            cat = _resolve_category(str(explicit_cat)) if explicit_cat else _infer_entry_category(text, None)[0]
            breaking = bool(item.get("breaking", cat == "breaking"))
            scope = str(item.get("scope", "")).strip() or _extract_scope(text)
            refs = list(item.get("refs") or _extract_refs(text))
            user_facing = bool(item.get("user_facing", cat in {"feature", "improvement", "fix", "breaking", "security"}))
            normalized.append(
                {
                    "category": cat,
                    "scope": scope,
                    "text": text,
                    "breaking": breaking,
                    "user_facing": user_facing,
                    "refs": refs,
                }
            )

    if markdown and str(markdown).strip():
        heading_cat: str | None = None
        for raw_line in str(markdown).splitlines():
            line = raw_line.strip()
            if not line:
                continue
            heading = re.match(r"^#{1,4}\s+(.*)$", line)
            if heading:
                heading_cat = _resolve_category(heading.group(1))
                continue
            bullet = re.match(r"^[-*+]\s+(.*)$", line)
            if bullet:
                text = bullet.group(1).strip()
                if not text:
                    continue
                cat, inferred_break = _infer_entry_category(text, heading_cat)
                scope = _extract_scope(text)
                refs = _extract_refs(text)
                normalized.append(
                    {
                        "category": cat,
                        "scope": scope,
                        "text": text,
                        "breaking": inferred_break or cat == "breaking",
                        "user_facing": cat in {"feature", "improvement", "fix", "breaking", "security"},
                        "refs": refs,
                    }
                )

    counts: dict[str, int] = {cat: 0 for cat in CATEGORY_ORDER}
    all_refs: list[str] = []
    for item in normalized:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
        for ref in item["refs"]:
            if ref not in all_refs:
                all_refs.append(ref)

    has_breaking = any(item["breaking"] for item in normalized)
    has_security = counts.get("security", 0) > 0
    if has_breaking:
        impact_level = "major"
    elif has_security or counts.get("feature", 0) > 0:
        impact_level = "minor"
    else:
        impact_level = "patch"

    return {
        "version": ver,
        "entry_count": len(normalized),
        "impact_level": impact_level,
        "has_breaking": has_breaking,
        "has_security": has_security,
        "category_counts": {k: v for k, v in counts.items() if v > 0},
        "refs": all_refs,
        "entries": normalized,
    }


def _strip_conv_prefix(text: str) -> str:
    return re.sub(r"^[a-zA-Z]+(\([^)]+\))?!?\s*:\s*", "", text).strip()


def build_audience_digests(
    product: str,
    version: str,
    release_date: str = "2026-06-20",
    markdown: str = "",
    entries: list[dict[str, Any]] | None = None,
    release_url: str = DEFAULT_RELEASE_URL,
    docs_url: str = DEFAULT_DOCS_URL,
) -> dict[str, Any]:
    """Generate executive, developer, and end-user digests from release notes."""
    prod = str(product).strip()
    ver = str(version).strip()
    if not prod or not ver:
        raise ValueError("product and version must be non-empty strings")
    rel_url = _validate_url(release_url, DEFAULT_RELEASE_URL)
    doc_url = _validate_url(docs_url, DEFAULT_DOCS_URL)

    parsed = parse_release_notes(version=ver, markdown=markdown, entries=entries)
    items = parsed["entries"]

    counts = parsed["category_counts"]
    exec_lines = [
        f"## {prod} {ver} — Executive Summary ({release_date})",
        "",
        f"Impact Level: **{parsed['impact_level'].upper()}** | Total Changes: **{parsed['entry_count']}**",
    ]
    if parsed["has_breaking"]:
        exec_lines.append("Attention: Includes breaking changes requiring migration coordination.")
    if parsed["has_security"]:
        exec_lines.append("Security: Contains security remediation items; prioritize rollout.")
    exec_lines.append("")
    for cat in CATEGORY_ORDER:
        cnt = counts.get(cat, 0)
        if cnt > 0:
            exec_lines.append(f"- {CATEGORY_LABELS[cat]}: {cnt} item(s)")
    exec_lines.extend(["", f"Release hub: {rel_url}/{ver.lower()}"])

    dev_lines = [f"## {prod} {ver} — Developer Notes ({release_date})"]
    for cat in CATEGORY_ORDER:
        group = [e for e in items if e["category"] == cat]
        if not group:
            continue
        dev_lines.extend(["", f"### {CATEGORY_LABELS[cat]}"])
        for e in group:
            ref_suffix = f" ({', '.join(e['refs'])})" if e["refs"] else ""
            scope_prefix = f"[{e['scope']}] " if e["scope"] != "general" else ""
            dev_lines.append(f"- {scope_prefix}{e['text']}{ref_suffix}")
    dev_lines.extend(["", f"Migration & API docs: {doc_url}/{ver.lower()}"])

    user_items = [e for e in items if e["user_facing"] and e["category"] != "docs"]
    user_lines = [
        f"## What's New in {prod} {ver}",
        "",
    ]
    if user_items:
        highlights = user_items[:6]
        for e in highlights:
            clean = _strip_conv_prefix(e["text"])
            badge = "Important" if e["breaking"] else ("Security" if e["category"] == "security" else "Update")
            user_lines.append(f"- [{badge}] {clean}")
        if len(user_items) > len(highlights):
            user_lines.append(f"- Plus {len(user_items) - len(highlights)} additional improvements and fixes.")
    else:
        user_lines.append("- Routine maintenance and documentation updates.")
    user_lines.extend(["", f"Read the full notes: {rel_url}/{ver.lower()}"])

    return {
        "product": prod,
        "version": ver,
        "release_date": release_date,
        "impact_level": parsed["impact_level"],
        "entry_count": parsed["entry_count"],
        "has_breaking": parsed["has_breaking"],
        "digests": {
            "executive": "\n".join(exec_lines),
            "developer": "\n".join(dev_lines),
            "end_user": "\n".join(user_lines),
        },
        "urls": {
            "release_url": f"{rel_url}/{ver.lower()}",
            "docs_url": f"{doc_url}/{ver.lower()}",
        },
    }


def _hard_wrap_line(line: str, width: int) -> list[str]:
    pieces: list[str] = []
    remaining = line
    while len(remaining) > width:
        cut = remaining.rfind(" ", 0, width + 1)
        if cut <= width // 3:
            cut = width
        pieces.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()
    if remaining:
        pieces.append(remaining)
    return pieces


def split_for_channel(
    text: str,
    channel: str = "chat_card",
    max_chars: int | None = None,
    include_part_markers: bool = True,
) -> dict[str, Any]:
    """Split announcement text into ordered chunks respecting channel char limits."""
    ch = str(channel).strip().lower()
    if ch not in CHANNEL_LIMITS:
        raise ValueError(f"Unsupported channel: {channel!r}. Expected one of {sorted(CHANNEL_LIMITS)}")
    limit = int(max_chars) if max_chars is not None else CHANNEL_LIMITS[ch]
    if limit < 40:
        raise ValueError("max_chars must be >= 40")

    cleaned = str(text or "").strip()
    if not cleaned:
        return {"channel": ch, "limit": limit, "chunk_count": 0, "was_split": False, "chunks": []}

    marker_reserve = 12 if include_part_markers else 0
    usable = max(20, limit - marker_reserve)

    if len(cleaned) <= limit:
        return {
            "channel": ch,
            "limit": limit,
            "chunk_count": 1,
            "was_split": False,
            "chunks": [cleaned],
        }

    expanded_lines: list[str] = []
    for raw_line in cleaned.splitlines():
        if len(raw_line) <= usable:
            expanded_lines.append(raw_line)
        else:
            expanded_lines.extend(_hard_wrap_line(raw_line, usable))

    raw_chunks: list[str] = []
    buffer: list[str] = []
    buf_len = 0
    for line in expanded_lines:
        addition = len(line) + (1 if buffer else 0)
        if buffer and buf_len + addition > usable:
            raw_chunks.append("\n".join(buffer).strip())
            buffer = [line]
            buf_len = len(line)
        else:
            buffer.append(line)
            buf_len += addition
    if buffer:
        raw_chunks.append("\n".join(buffer).strip())

    total = len(raw_chunks)
    if include_part_markers and total > 1:
        chunks = [f"[{idx}/{total}]\n{part}" for idx, part in enumerate(raw_chunks, start=1)]
    else:
        chunks = raw_chunks

    return {
        "channel": ch,
        "limit": limit,
        "chunk_count": len(chunks),
        "was_split": len(chunks) > 1,
        "max_chunk_chars": max(len(c) for c in chunks),
        "chunks": chunks,
    }


def build_rollout_cta_cards(
    product: str,
    version: str,
    stage: str = "ga",
    summary: str = "",
    markdown: str = "",
    entries: list[dict[str, Any]] | None = None,
    rollout_pct: int = 100,
    release_url: str = DEFAULT_RELEASE_URL,
    docs_url: str = DEFAULT_DOCS_URL,
    channels: list[str] | None = None,
) -> dict[str, Any]:
    """Generate staged rollout CTA broadcast cards for selected channels."""
    prod = str(product).strip()
    ver = str(version).strip()
    if not prod or not ver:
        raise ValueError("product and version must be non-empty strings")
    stage_key = str(stage).strip().lower()
    if stage_key not in ROLLOUT_STAGE_LABELS:
        raise ValueError(f"Unsupported stage: {stage!r}. Expected one of {sorted(ROLLOUT_STAGE_LABELS)}")
    pct = int(rollout_pct)
    if pct < 0 or pct > 100:
        raise ValueError("rollout_pct must be between 0 and 100")

    digests = build_audience_digests(
        product=prod,
        version=ver,
        markdown=markdown,
        entries=entries,
        release_url=release_url,
        docs_url=docs_url,
    )
    rel_link = digests["urls"]["release_url"]
    doc_link = digests["urls"]["docs_url"]
    rollback_link = f"{rel_link}/rollback"

    chosen = [str(c).strip().lower() for c in (channels or ["short_post", "chat_card", "status_page"])]
    headline = f"[{ROLLOUT_STAGE_LABELS[stage_key]}] {prod} {ver} ({pct}%)"
    lead = summary.strip() or (
        f"{prod} {ver} has entered {ROLLOUT_STAGE_LABELS[stage_key]} with {digests['entry_count']} change(s)."
    )

    actions = [
        {"label": "Release Notes", "url": rel_link, "style": "primary"},
        {"label": "Upgrade Guide", "url": doc_link, "style": "default"},
    ]
    if stage_key in {"canary", "beta", "partial", "rollback"}:
        actions.append({"label": "Rollback Runbook", "url": rollback_link, "style": "danger"})

    cards: dict[str, dict[str, Any]] = {}
    for ch in chosen:
        if ch not in CHANNEL_LIMITS:
            raise ValueError(f"Unsupported channel: {ch!r}")
        body_source = lead if ch in {"short_post", "mobile_push"} else digests["digests"]["end_user"]
        split_result = split_for_channel(f"{headline}\n\n{body_source}", channel=ch)
        cards[ch] = {
            "headline": headline,
            "stage": stage_key,
            "rollout_pct": pct,
            "impact_level": digests["impact_level"],
            "has_breaking": digests["has_breaking"],
            "chunk_count": split_result["chunk_count"],
            "chunks": split_result["chunks"],
            "actions": actions,
        }

    return {
        "product": prod,
        "version": ver,
        "stage": stage_key,
        "rollout_pct": pct,
        "channel_count": len(cards),
        "cards": cards,
    }


TOOL_HANDLERS = {
    "parse_release_notes": parse_release_notes,
    "build_audience_digests": build_audience_digests,
    "split_for_channel": split_for_channel,
    "build_rollout_cta_cards": build_rollout_cta_cards,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Release Announcement & Multi-Channel Broadcast Builder CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
