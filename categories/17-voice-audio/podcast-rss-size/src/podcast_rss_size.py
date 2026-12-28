"""Offline podcast RSS XML byte-size auditor, HTML bloat finder, and archive truncation planner."""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-podcast-rss-size"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_feed_byte_size",
        "description": "Measure podcast RSS UTF-8 byte size, gzip estimate, and check against 512KB/1MB directory limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "warn_bytes": {"type": "integer", "default": 524288},
                "max_bytes": {"type": "integer", "default": 1048576},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "find_bloated_episodes",
        "description": "Rank largest RSS episodes and estimate savings from stripping excessive HTML show-note markup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "top_n": {"type": "integer", "default": 5},
                "bloat_threshold_bytes": {"type": "integer", "default": 4096},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "plan_archive_truncation",
        "description": "Compute how many oldest episodes to archive to bring a podcast RSS feed under target_bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "target_bytes": {"type": "integer", "default": 524288},
                "keep_latest": {"type": "integer", "default": 1},
                "keep_trailers": {"type": "boolean", "default": True},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "prune_feed_to_budget",
        "description": "Prune oldest removable episodes offline to emit a valid RSS XML feed under target_bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "target_bytes": {"type": "integer", "default": 524288},
                "keep_latest": {"type": "integer", "default": 1},
                "keep_trailers": {"type": "boolean", "default": True},
            },
            "required": ["xml_content"],
        },
    },
]


def _local(tag: str) -> str:
    return tag.split("}", 1)[1].lower() if "}" in tag else tag.lower()


def _parse_feed(xml_content: str) -> tuple[ET.Element, ET.Element, list[ET.Element]]:
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError("xml_content must be a non-empty string.")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", xml_content, flags=re.IGNORECASE):
        raise ValueError("Unsafe XML declaration (DOCTYPE/ENTITY) is forbidden.")
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML: {exc}") from exc
    channel = None
    for ch in root:
        if _local(ch.tag) == "channel":
            channel = ch
            break
    if channel is None:
        raise ValueError("Missing RSS <channel> element.")
    items = [ch for ch in channel if _local(ch.tag) == "item"]
    return root, channel, items


def _item_child_text(item: ET.Element, names: tuple[str, ...]) -> str:
    targets = {n.lower() for n in names}
    for ch in item:
        if _local(ch.tag) in targets and ch.text:
            return ch.text
    return ""


def _html_bloat_bytes(text: str) -> int:
    stripped = re.sub(r"<[^>]+>", "", text)
    return max(0, len(text.encode("utf-8")) - len(stripped.encode("utf-8")))


def _item_size_metrics(item: ET.Element, idx: int) -> dict[str, Any]:
    raw_bytes = len(ET.tostring(item, encoding="utf-8"))
    title = _item_child_text(item, ("title",)).strip() or f"(Episode {idx})"
    guid = _item_child_text(item, ("guid",)).strip()
    ep_type = _item_child_text(item, ("episodeType",)).strip().lower()
    desc = _item_child_text(item, ("description", "summary"))
    encoded = _item_child_text(item, ("encoded",))
    html_overhead = _html_bloat_bytes(desc) + _html_bloat_bytes(encoded)
    tag_count = len(re.findall(r"<[^>]+>", desc)) + len(re.findall(r"<[^>]+>", encoded))
    return {
        "index": idx,
        "title": title,
        "guid": guid,
        "episode_type": ep_type or "full",
        "item_bytes": raw_bytes,
        "html_markup_bytes": html_overhead,
        "html_tag_count": tag_count,
        "has_encoded_html": bool(encoded.strip()),
    }


def audit_feed_byte_size(
    xml_content: str,
    warn_bytes: int = 524288,
    max_bytes: int = 1048576,
) -> dict[str, Any]:
    """Audit UTF-8 byte size, gzip estimate, and directory limit status."""
    _, _, items = _parse_feed(xml_content)
    raw = xml_content.encode("utf-8")
    total_bytes = len(raw)
    gzip_bytes = len(gzip.compress(raw, compresslevel=6))
    item_metrics = [_item_size_metrics(it, i) for i, it in enumerate(items, start=1)]
    items_total = sum(m["item_bytes"] for m in item_metrics)
    channel_overhead = max(0, total_bytes - items_total)
    avg_item = round(items_total / len(item_metrics), 1) if item_metrics else 0.0
    html_total = sum(m["html_markup_bytes"] for m in item_metrics)

    if total_bytes > int(max_bytes):
        status = "over_limit"
    elif total_bytes > int(warn_bytes):
        status = "warning"
    else:
        status = "ok"

    est_max_eps = int(max(0, int(max_bytes) - channel_overhead) // max(1.0, avg_item)) if avg_item > 0 else 0
    return {
        "status": status,
        "passed": status != "over_limit",
        "total_bytes": total_bytes,
        "gzip_bytes": gzip_bytes,
        "compression_ratio": round(gzip_bytes / total_bytes, 4) if total_bytes else 1.0,
        "episode_count": len(item_metrics),
        "channel_overhead_bytes": channel_overhead,
        "avg_episode_bytes": avg_item,
        "total_html_markup_bytes": html_total,
        "warn_bytes": int(warn_bytes),
        "max_bytes": int(max_bytes),
        "estimated_max_episodes": est_max_eps,
    }


def find_bloated_episodes(
    xml_content: str,
    top_n: int = 5,
    bloat_threshold_bytes: int = 4096,
) -> dict[str, Any]:
    """Rank largest episodes and flag bloated HTML show notes."""
    _, _, items = _parse_feed(xml_content)
    metrics = [_item_size_metrics(it, i) for i, it in enumerate(items, start=1)]
    metrics.sort(key=lambda m: m["item_bytes"], reverse=True)
    flagged = [m for m in metrics if m["item_bytes"] >= int(bloat_threshold_bytes)]
    return {
        "episode_count": len(metrics),
        "flagged_count": len(flagged),
        "bloat_threshold_bytes": int(bloat_threshold_bytes),
        "potential_html_savings_bytes": sum(m["html_markup_bytes"] for m in flagged),
        "largest_episodes": metrics[: max(1, int(top_n))],
    }


def _select_prune_indices(
    items: list[ET.Element],
    total_bytes: int,
    target_bytes: int,
    keep_latest: int,
    keep_trailers: bool,
) -> tuple[list[int], int]:
    """Return 0-based indices of oldest removable items to reach target_bytes."""
    if total_bytes <= target_bytes:
        return [], total_bytes
    metrics = [_item_size_metrics(it, i) for i, it in enumerate(items)]
    keep_set = set(range(min(len(items), max(0, int(keep_latest)))))
    if keep_trailers:
        for m in metrics:
            if m["episode_type"] == "trailer":
                keep_set.add(m["index"])

    remove_indices: list[int] = []
    est_bytes = total_bytes
    # Remove from oldest (end of feed) backwards
    for idx in range(len(items) - 1, -1, -1):
        if est_bytes <= target_bytes:
            break
        if idx in keep_set:
            continue
        remove_indices.append(idx)
        est_bytes -= metrics[idx]["item_bytes"]
    return remove_indices, max(0, est_bytes)


def plan_archive_truncation(
    xml_content: str,
    target_bytes: int = 524288,
    keep_latest: int = 1,
    keep_trailers: bool = True,
) -> dict[str, Any]:
    """Calculate how many oldest episodes to archive to stay under target_bytes."""
    if int(target_bytes) < 100:
        raise ValueError("target_bytes must be >= 100.")
    _, _, items = _parse_feed(xml_content)
    total_bytes = len(xml_content.encode("utf-8"))
    remove_idxs, est_after = _select_prune_indices(items, total_bytes, int(target_bytes), keep_latest, keep_trailers)
    archived = []
    for idx in remove_idxs:
        m = _item_size_metrics(items[idx], idx + 1)
        archived.append({"title": m["title"], "guid": m["guid"], "item_bytes": m["item_bytes"]})
    return {
        "current_bytes": total_bytes,
        "target_bytes": int(target_bytes),
        "estimated_after_bytes": est_after,
        "meets_budget": est_after <= int(target_bytes),
        "episode_count": len(items),
        "archive_count": len(archived),
        "keep_count": len(items) - len(archived),
        "archived_episodes": archived,
    }


def prune_feed_to_budget(
    xml_content: str,
    target_bytes: int = 524288,
    keep_latest: int = 1,
    keep_trailers: bool = True,
) -> dict[str, Any]:
    """Remove oldest removable <item> nodes and emit a valid RSS XML feed under target_bytes."""
    if int(target_bytes) < 100:
        raise ValueError("target_bytes must be >= 100.")
    root, channel, items = _parse_feed(xml_content)
    total_bytes = len(xml_content.encode("utf-8"))
    remove_idxs, _ = _select_prune_indices(items, total_bytes, int(target_bytes), keep_latest, keep_trailers)
    remove_set = set(remove_idxs)
    for idx, item in enumerate(items):
        if idx in remove_set:
            channel.remove(item)
    pruned_xml = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"
    after_bytes = len(pruned_xml.encode("utf-8"))
    return {
        "original_bytes": total_bytes,
        "pruned_bytes": after_bytes,
        "target_bytes": int(target_bytes),
        "meets_budget": after_bytes <= int(target_bytes),
        "removed_count": len(remove_set),
        "kept_count": len(items) - len(remove_set),
        "pruned_xml": pruned_xml,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "audit_feed_byte_size":
        return audit_feed_byte_size(**args)
    if name == "find_bloated_episodes":
        return find_bloated_episodes(**args)
    if name == "plan_archive_truncation":
        return plan_archive_truncation(**args)
    if name == "prune_feed_to_budget":
        return prune_feed_to_budget(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Feed Byte-Size & Episode Cap QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
