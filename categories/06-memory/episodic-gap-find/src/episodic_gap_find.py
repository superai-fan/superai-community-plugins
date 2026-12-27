"""Pure-stdlib episodic memory timeline coverage and redundancy analyzer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

PLUGIN_ID = "superai-episodic-gap-find"

_DEFAULT_REQUIRED_FIELDS = ("who", "what", "where", "outcome")
_SEG_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_gaps",
        "description": "Detect silent timeline gaps longer than gap_hours between episodic memory records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episodes": {"type": "array", "items": {"type": "object"}},
                "gap_hours": {"type": "number"},
            },
            "required": ["episodes"],
        },
    },
    {
        "name": "find_burst_duplicates",
        "description": "Detect bursty near-duplicate episode pairs occurring within window_minutes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episodes": {"type": "array", "items": {"type": "object"}},
                "window_minutes": {"type": "number"},
                "min_similarity": {"type": "number"},
            },
            "required": ["episodes"],
        },
    },
    {
        "name": "audit_context",
        "description": "Audit episodes for missing context fields (who, what, where, outcome).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episodes": {"type": "array", "items": {"type": "object"}},
                "required_fields": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["episodes"],
        },
    },
    {
        "name": "analyze_tag_drift",
        "description": "Compare tag frequencies between early and late halves of the episodic timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episodes": {"type": "array", "items": {"type": "object"}},
                "min_delta": {"type": "number"},
            },
            "required": ["episodes"],
        },
    },
    {
        "name": "suggest_consolidation",
        "description": "Identify dense episodic windows suitable for summary consolidation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episodes": {"type": "array", "items": {"type": "object"}},
                "window_hours": {"type": "number"},
                "min_episodes": {"type": "integer"},
            },
            "required": ["episodes"],
        },
    },
]


def _parse_ts(value: Any, idx: int) -> datetime:
    """Parse an ISO-8601 timestamp string or epoch seconds into a UTC datetime."""
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise ValueError(f"Episode at index {idx} has empty timestamp")
        if len(raw) == 10 and "T" not in raw and " " not in raw:
            raw += "T00:00:00+00:00"
        elif raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    raise ValueError(f"Episode at index {idx} requires valid timestamp")


def _tokenize(text: str) -> set[str]:
    """Extract normalized EN word and CJK bigram token set."""
    toks: set[str] = set()
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                toks.add(seg)
            else:
                for i in range(len(seg) - 1):
                    toks.add(seg[i : i + 2])
        else:
            if len(seg) >= 2:
                toks.add(seg.lower())
    return toks


def _jaccard(a: set[str], b: set[str]) -> float:
    """Compute Jaccard similarity between two token sets."""
    if not a or not b:
        return 0.0
    inter = len(a.intersection(b))
    return (inter / len(a.union(b))) if inter else 0.0


def _normalize_episodes(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate, normalize, and chronologically sort episodic memory records."""
    if not isinstance(episodes, list):
        raise ValueError("episodes must be a list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(episodes):
        if not isinstance(raw, dict):
            raise ValueError(f"Episode at index {idx} must be an object")
        eid = str(raw.get("id", f"ep-{idx + 1}")).strip()
        if not eid or eid in seen:
            raise ValueError(f"Invalid or duplicate episode id: {eid!r}")
        seen.add(eid)
        ts = _parse_ts(raw.get("timestamp"), idx)
        tags_raw = raw.get("tags", [])
        tags = sorted({str(t).strip().lower() for t in tags_raw if str(t).strip()}) if isinstance(tags_raw, list) else []
        what = str(raw.get("what", raw.get("text", raw.get("summary", ""))) or "").strip()
        who = str(raw.get("who", "") or "").strip()
        where = str(raw.get("where", "") or "").strip()
        outcome = str(raw.get("outcome", "") or "").strip()
        out.append({
            "id": eid,
            "timestamp": ts,
            "timestamp_iso": ts.isoformat(),
            "who": who,
            "what": what,
            "where": where,
            "outcome": outcome,
            "tags": tags,
            "raw": raw,
            "_tokens": _tokenize(f"{what} {who} {where} {outcome}"),
        })
    out.sort(key=lambda e: (e["timestamp"], e["id"]))
    return out


def detect_gaps(episodes: list[dict[str, Any]], gap_hours: float = 24.0) -> dict[str, Any]:
    """Detect silent intervals exceeding gap_hours."""
    if gap_hours <= 0:
        raise ValueError("gap_hours must be positive")
    norm = _normalize_episodes(episodes)
    gaps: list[dict[str, Any]] = []
    for i in range(len(norm) - 1):
        a, b = norm[i], norm[i + 1]
        delta_h = (b["timestamp"] - a["timestamp"]).total_seconds() / 3600.0
        if delta_h > gap_hours:
            gaps.append({
                "after_id": a["id"],
                "before_id": b["id"],
                "gap_start": a["timestamp_iso"],
                "gap_end": b["timestamp_iso"],
                "gap_hours": round(delta_h, 2),
            })
    span_h = ((norm[-1]["timestamp"] - norm[0]["timestamp"]).total_seconds() / 3600.0) if len(norm) >= 2 else 0.0
    silent_h = sum(g["gap_hours"] for g in gaps)
    return {
        "episode_count": len(norm),
        "threshold_hours": gap_hours,
        "total_span_hours": round(span_h, 2),
        "gap_count": len(gaps),
        "silent_hours_total": round(silent_h, 2),
        "coverage_ratio": round(1.0 - (silent_h / span_h), 4) if span_h > 0 else 1.0,
        "gaps": gaps,
    }


def find_burst_duplicates(
    episodes: list[dict[str, Any]],
    window_minutes: float = 60.0,
    min_similarity: float = 0.55,
) -> dict[str, Any]:
    """Identify near-duplicate episode bursts occurring within window_minutes."""
    if window_minutes <= 0:
        raise ValueError("window_minutes must be positive")
    if not (0.1 <= min_similarity <= 1.0):
        raise ValueError("min_similarity must be within [0.1, 1.0]")
    norm = _normalize_episodes(episodes)
    pairs: list[dict[str, Any]] = []
    for i in range(len(norm)):
        a = norm[i]
        for j in range(i + 1, len(norm)):
            b = norm[j]
            diff_m = (b["timestamp"] - a["timestamp"]).total_seconds() / 60.0
            if diff_m > window_minutes:
                break
            sim = _jaccard(a["_tokens"], b["_tokens"])
            if sim >= min_similarity:
                pairs.append({
                    "pair": [a["id"], b["id"]],
                    "minutes_apart": round(diff_m, 2),
                    "similarity": round(sim, 4),
                })
    return {
        "episode_count": len(norm),
        "window_minutes": window_minutes,
        "min_similarity": min_similarity,
        "duplicate_pair_count": len(pairs),
        "duplicates": pairs,
    }


def audit_context(
    episodes: list[dict[str, Any]],
    required_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Audit episodes for missing context fields (who, what, where, outcome)."""
    norm = _normalize_episodes(episodes)
    fields = [str(f).strip() for f in (required_fields or list(_DEFAULT_REQUIRED_FIELDS)) if str(f).strip()]
    if not fields:
        raise ValueError("required_fields must be non-empty")
    missing_by_field: Counter[str] = Counter()
    incomplete: list[dict[str, Any]] = []
    complete_slots = 0
    total_slots = len(norm) * len(fields)

    for ep in norm:
        missing = []
        for f in fields:
            val = ep.get(f) if f in ("who", "what", "where", "outcome") else ep["raw"].get(f)
            if val is None or str(val).strip() == "":
                missing.append(f)
                missing_by_field[f] += 1
            else:
                complete_slots += 1
        if missing:
            incomplete.append({"id": ep["id"], "timestamp": ep["timestamp_iso"], "missing_fields": missing})

    return {
        "episode_count": len(norm),
        "required_fields": fields,
        "complete_episode_count": len(norm) - len(incomplete),
        "incomplete_episode_count": len(incomplete),
        "completeness_ratio": round(complete_slots / total_slots, 4) if total_slots else 1.0,
        "missing_counts_by_field": dict(sorted(missing_by_field.items())),
        "incomplete_episodes": incomplete,
    }


def analyze_tag_drift(
    episodes: list[dict[str, Any]],
    min_delta: float = 0.15,
) -> dict[str, Any]:
    """Compare tag shares in early vs late halves of the timeline."""
    norm = _normalize_episodes(episodes)
    if len(norm) < 2:
        return {"episode_count": len(norm), "emerging_tags": [], "fading_tags": [], "stable_tags": []}
    mid = len(norm) // 2
    early = norm[:mid]
    late = norm[mid:]
    ec: Counter[str] = Counter()
    lc: Counter[str] = Counter()
    for e in early:
        ec.update(e["tags"])
    for e in late:
        lc.update(e["tags"])
    all_tags = sorted(set(ec).union(lc))
    emerging = []
    fading = []
    stable = []
    for tag in all_tags:
        es = ec.get(tag, 0) / max(1, len(early))
        ls = lc.get(tag, 0) / max(1, len(late))
        delta = round(ls - es, 4)
        row = {"tag": tag, "early_share": round(es, 4), "late_share": round(ls, 4), "delta": delta}
        if delta >= min_delta:
            emerging.append(row)
        elif delta <= -min_delta:
            fading.append(row)
        else:
            stable.append(row)
    return {
        "episode_count": len(norm),
        "early_count": len(early),
        "late_count": len(late),
        "emerging_tags": sorted(emerging, key=lambda r: (-r["delta"], r["tag"])),
        "fading_tags": sorted(fading, key=lambda r: (r["delta"], r["tag"])),
        "stable_tags": stable,
    }


def suggest_consolidation(
    episodes: list[dict[str, Any]],
    window_hours: float = 6.0,
    min_episodes: int = 3,
) -> dict[str, Any]:
    """Group dense episodic bursts into recommended consolidation windows."""
    if window_hours <= 0 or min_episodes < 2:
        raise ValueError("window_hours must be > 0 and min_episodes >= 2")
    norm = _normalize_episodes(episodes)
    windows: list[dict[str, Any]] = []
    used: set[int] = set()
    i = 0
    while i < len(norm):
        if i in used:
            i += 1
            continue
        end_limit = norm[i]["timestamp"] + timedelta(hours=window_hours)
        group = [norm[i]]
        j = i + 1
        while j < len(norm) and norm[j]["timestamp"] <= end_limit:
            group.append(norm[j])
            j += 1
        if len(group) >= min_episodes:
            tags = Counter(t for ep in group for t in ep["tags"])
            windows.append({
                "window_start": group[0]["timestamp_iso"],
                "window_end": group[-1]["timestamp_iso"],
                "episode_count": len(group),
                "episode_ids": [ep["id"] for ep in group],
                "top_tags": [t for t, _ in tags.most_common(5)],
            })
            for k in range(i, j):
                used.add(k)
            i = j
        else:
            i += 1
    return {
        "window_hours": window_hours,
        "min_episodes": min_episodes,
        "window_count": len(windows),
        "windows": windows,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "detect_gaps":
            result = detect_gaps(args["episodes"], gap_hours=float(args.get("gap_hours", 24.0)))
        elif tool_name == "find_burst_duplicates":
            result = find_burst_duplicates(
                args["episodes"],
                window_minutes=float(args.get("window_minutes", 60.0)),
                min_similarity=float(args.get("min_similarity", 0.55)),
            )
        elif tool_name == "audit_context":
            result = audit_context(args["episodes"], required_fields=args.get("required_fields"))
        elif tool_name == "analyze_tag_drift":
            result = analyze_tag_drift(args["episodes"], min_delta=float(args.get("min_delta", 0.15)))
        elif tool_name == "suggest_consolidation":
            result = suggest_consolidation(
                args["episodes"],
                window_hours=float(args.get("window_hours", 6.0)),
                min_episodes=int(args.get("min_episodes", 3)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Episodic memory gap and redundancy analyzer")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
