"""Multi-channel message normalizer, exact/SimHash deduplicator, and chronological merger."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-message-dedup-merge"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_messages",
        "description": "Normalize heterogeneous message records from different channels into a canonical format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "default_channel": {"type": "string", "default": "default"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "find_duplicates",
        "description": "Detect exact and 64-bit SimHash near-duplicate messages with Hamming distances.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "hamming_threshold": {"type": "integer", "minimum": 0, "maximum": 64, "default": 4},
                "same_role_only": {"type": "boolean", "default": True},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "dedup_and_merge",
        "description": "Normalize, deduplicate, and chronologically merge multiple message threads across channels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "items": {"type": "object"}},
                "hamming_threshold": {"type": "integer", "minimum": 0, "maximum": 64, "default": 4},
                "same_role_only": {"type": "boolean", "default": True},
                "time_window_seconds": {"type": "integer", "minimum": 0, "default": 0},
            },
            "required": ["threads"],
        },
    },
]

_ROLE_MAP = {
    "user": "user",
    "human": "user",
    "customer": "user",
    "me": "user",
    "assistant": "assistant",
    "bot": "assistant",
    "ai": "assistant",
    "model": "assistant",
    "agent": "assistant",
    "system": "system",
    "tool": "tool",
}
_WS_RE = re.compile(r"\s+")
_PUNCT_STRIP_RE = re.compile(r"[^\w\u3400-\u4dbf\u4e00-\u9fff]+")
_WORD_RE = re.compile(r"[a-z0-9_]+")


def _parse_timestamp(raw: Any) -> tuple[float, str]:
    if raw is None or raw == "":
        return (0.0, "")
    if isinstance(raw, (int, float)):
        dt = datetime.fromtimestamp(float(raw), tz=timezone.utc)
        return (float(raw), dt.isoformat().replace("+00:00", "Z"))
    text = str(raw).strip()
    if not text:
        return (0.0, "")
    try:
        iso = text[:-1] + "+00:00" if text.endswith("Z") else text
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ts = dt.timestamp()
        return (ts, dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"))
    except ValueError:
        return (0.0, text)


def _canonical_text(text: str) -> str:
    low = _PUNCT_STRIP_RE.sub(" ", text.lower())
    return _WS_RE.sub(" ", low).strip()


def _simhash_features(text: str) -> list[str]:
    canon = _canonical_text(text)
    words = _WORD_RE.findall(canon)
    cjk_chars = re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]", canon)
    cjk_grams = [cjk_chars[i] + cjk_chars[i + 1] for i in range(len(cjk_chars) - 1)]
    feats = words + cjk_grams
    if not feats and canon:
        return [canon]
    return feats


def compute_simhash(text: str) -> int:
    """Compute a deterministic 64-bit SimHash fingerprint for bilingual text."""
    feats = _simhash_features(text)
    if not feats:
        return 0
    weights = [0] * 64
    for feat in feats:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "big")
        for bit in range(64):
            if (h >> bit) & 1:
                weights[bit] += 1
            else:
                weights[bit] -= 1
    out = 0
    for bit, w in enumerate(weights):
        if w > 0:
            out |= 1 << bit
    return out


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def _normalize_one(msg: dict[str, Any], default_channel: str, order: int) -> dict[str, Any]:
    raw_role = str(msg.get("role") or msg.get("sender_role") or msg.get("author_type") or "user").strip().lower()
    role = _ROLE_MAP.get(raw_role, raw_role or "user")
    content = str(msg.get("content") if "content" in msg else msg.get("text", "")).strip()
    content = re.sub(r"\r\n?", "\n", content)
    channel = str(msg.get("channel") or msg.get("source") or default_channel).strip().lower() or "default"
    epoch, iso_ts = _parse_timestamp(msg.get("timestamp") or msg.get("created_at") or msg.get("time"))
    canon = _canonical_text(content)
    exact_hash = hashlib.sha256(f"{role}|{canon}".encode("utf-8")).hexdigest()[:16]
    sh = compute_simhash(content)
    return {
        "order": order,
        "role": role,
        "sender": str(msg.get("sender") or msg.get("name") or "").strip(),
        "content": content,
        "channel": channel,
        "timestamp": iso_ts,
        "epoch": epoch,
        "exact_hash": exact_hash,
        "simhash": f"{sh:016x}",
        "_sh_int": sh,
    }


def _strip_internal(item: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in item.items() if not k.startswith("_")}


def _normalize_messages(args: dict[str, Any]) -> dict[str, Any]:
    raw_msgs = args.get("messages")
    if not isinstance(raw_msgs, list):
        raise ValueError("'messages' must be a list of objects")
    default_ch = str(args.get("default_channel", "default"))
    normalized = []
    for idx, m in enumerate(raw_msgs):
        if not isinstance(m, dict):
            raise ValueError(f"Message at index {idx} must be an object")
        normalized.append(_strip_internal(_normalize_one(m, default_ch, idx)))
    return {"count": len(normalized), "messages": normalized}


def _find_duplicates(args: dict[str, Any]) -> dict[str, Any]:
    raw_msgs = args.get("messages")
    if not isinstance(raw_msgs, list):
        raise ValueError("'messages' must be a list of objects")
    threshold = int(args.get("hamming_threshold", 4))
    same_role_only = bool(args.get("same_role_only", True))
    if threshold < 0 or threshold > 64:
        raise ValueError("'hamming_threshold' must be between 0 and 64")

    items = [_normalize_one(m, "default", i) for i, m in enumerate(raw_msgs) if isinstance(m, dict)]
    groups: list[dict[str, Any]] = []
    visited: set[int] = set()

    for i, base in enumerate(items):
        if i in visited:
            continue
        members = [i]
        match_types: set[str] = set()
        for j in range(i + 1, len(items)):
            if j in visited:
                continue
            cand = items[j]
            if same_role_only and base["role"] != cand["role"]:
                continue
            if base["exact_hash"] == cand["exact_hash"]:
                members.append(j)
                match_types.add("exact")
            elif hamming_distance(base["_sh_int"], cand["_sh_int"]) <= threshold:
                members.append(j)
                match_types.add("simhash")
        if len(members) > 1:
            visited.update(members)
            groups.append({
                "representative_index": i,
                "duplicate_indices": members[1:],
                "match_type": "exact" if match_types == {"exact"} else ("simhash" if match_types == {"simhash"} else "mixed"),
                "channels": sorted({items[k]["channel"] for k in members}),
                "sample": base["content"][:100],
            })

    return {
        "total_messages": len(items),
        "duplicate_groups": groups,
        "duplicate_count": sum(len(g["duplicate_indices"]) for g in groups),
    }


def _dedup_and_merge(args: dict[str, Any]) -> dict[str, Any]:
    threads = args.get("threads")
    if not isinstance(threads, list):
        raise ValueError("'threads' must be a list of thread objects")
    threshold = int(args.get("hamming_threshold", 4))
    same_role_only = bool(args.get("same_role_only", True))
    time_window = max(0, int(args.get("time_window_seconds", 0)))
    if threshold < 0 or threshold > 64:
        raise ValueError("'hamming_threshold' must be between 0 and 64")

    all_items: list[dict[str, Any]] = []
    order = 0
    for t_idx, thread in enumerate(threads):
        if not isinstance(thread, dict):
            raise ValueError(f"Thread at index {t_idx} must be an object")
        ch = str(thread.get("channel") or f"channel-{t_idx}")
        msgs = thread.get("messages", [])
        if not isinstance(msgs, list):
            raise ValueError(f"Thread {ch} 'messages' must be a list")
        for m in msgs:
            if not isinstance(m, dict):
                continue
            all_items.append(_normalize_one(m, ch, order))
            order += 1

    all_items.sort(key=lambda item: (item["epoch"] if item["epoch"] > 0 else float("inf"), item["order"]))

    merged: list[dict[str, Any]] = []
    exact_removed = 0
    simhash_removed = 0

    for item in all_items:
        matched_target: dict[str, Any] | None = None
        match_kind = ""
        for kept in reversed(merged):
            if time_window > 0 and item["epoch"] > 0 and kept["epoch"] > 0:
                if abs(item["epoch"] - kept["epoch"]) > time_window:
                    continue
            if same_role_only and item["role"] != kept["role"]:
                continue
            if item["exact_hash"] == kept["exact_hash"]:
                matched_target = kept
                match_kind = "exact"
                break
            if hamming_distance(item["_sh_int"], kept["_sh_int"]) <= threshold:
                matched_target = kept
                match_kind = "simhash"
                break

        if matched_target is not None:
            if item["channel"] not in matched_target["channels"]:
                matched_target["channels"].append(item["channel"])
            matched_target["duplicate_count"] += 1
            if match_kind == "exact":
                exact_removed += 1
            else:
                simhash_removed += 1
        else:
            entry = dict(item)
            entry["channels"] = [item["channel"]]
            entry["duplicate_count"] = 0
            merged.append(entry)

    clean = []
    for item in merged:
        out = _strip_internal(item)
        out.pop("order", None)
        out.pop("epoch", None)
        out["channels"] = sorted(out["channels"])
        clean.append(out)

    return {
        "input_count": len(all_items),
        "merged_count": len(clean),
        "removed_total": exact_removed + simhash_removed,
        "exact_removed": exact_removed,
        "simhash_removed": simhash_removed,
        "messages": clean,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a standardized result envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "normalize_messages":
            return {"ok": True, "result": _normalize_messages(args)}
        if tool_name == "find_duplicates":
            return {"ok": True, "result": _find_duplicates(args)}
        if tool_name == "dedup_and_merge":
            return {"ok": True, "result": _dedup_and_merge(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Message Dedup Merge MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2
    res = handle_tool(parsed.tool, arguments)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
