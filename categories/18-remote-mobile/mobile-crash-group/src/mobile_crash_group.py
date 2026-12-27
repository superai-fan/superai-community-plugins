"""Mobile Stacktrace Normalizer & Crash Grouper - stdlib only.

Normalizes iOS, Android, and JS/React-Native crash stacktraces by stripping
memory offsets, line/column jitter, and build hashes; computes deterministic
SHA-256 crash fingerprints; and builds ranked triage digests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-crash-group"

_SYSTEM_FRAME_TOKENS = (
    "java.lang.",
    "java.util.",
    "android.os.",
    "android.view.",
    "android.app.",
    "androidx.",
    "kotlin.coroutines.",
    "libsystem_",
    "corefoundation",
    "uikitcore",
    "foundation",
    "dyld",
    "node:internal/",
    "react-dom/",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_stacktrace",
        "description": "Normalize an iOS, Android, or JS crash stacktrace by stripping memory offsets, line/column jitter, and classifying app vs system frames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stacktrace": {"type": "string", "description": "Raw multi-line crash stacktrace text."},
                "platform": {"type": "string", "enum": ["auto", "ios", "android", "js"], "description": "Platform hint (default auto)."},
            },
            "required": ["stacktrace"],
        },
    },
    {
        "name": "fingerprint_crash",
        "description": "Compute a deterministic SHA-256 signature fingerprint over exception type and top-N normalized app frames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stacktrace": {"type": "string", "description": "Raw multi-line crash stacktrace text."},
                "exception_type": {"type": "string", "description": "Optional explicit exception/signal name."},
                "top_frames": {"type": "integer", "description": "Number of top app frames hashed (default 4)."},
            },
            "required": ["stacktrace"],
        },
    },
    {
        "name": "group_crash_events",
        "description": "Cluster raw crash event dicts into ranked signature groups with counts, impacted users, and version spread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "description": "List of {event_id, user_id, app_version, fatal, stacktrace, exception_type} dicts."},
                "top_frames": {"type": "integer", "description": "Number of top app frames used for fingerprinting (default 4)."},
            },
            "required": ["events"],
        },
    },
    {
        "name": "render_triage_digest",
        "description": "Group crash events and render a concise Markdown triage digest sorted by impact score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "description": "List of raw crash event dicts."},
                "max_groups": {"type": "integer", "description": "Maximum groups displayed in digest (default 10)."},
            },
            "required": ["events"],
        },
    },
]


def _detect_platform(text: str) -> str:
    if re.search(r"\b(?:java\.|android\.|\.kt:|\.java:)", text):
        return "android"
    if re.search(r"(?:0x[0-9a-fA-F]{8,}|\bSIGABRT\b|\bSIGSEGV\b|\bEXC_BAD_ACCESS\b)", text):
        return "ios"
    if re.search(r"\b(?:TypeError|ReferenceError|RangeError|\.js:|\.ts:)", text):
        return "js"
    return "unknown"


def _strip_jitter(line: str) -> str:
    s = line.strip()
    s = re.sub(r"\b0x[0-9a-fA-F]+\b", "<ADDR>", s)
    s = re.sub(r"\+\s*\d+\b", "+<OFF>", s)
    s = re.sub(r"[:](\d+)[:](\d+)", ":<L>:<C>", s)
    s = re.sub(r"[:](\d+)\b", ":<L>", s)
    s = re.sub(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b", "<UUID>", s)
    s = re.sub(r"\bThread\s+\d+\b", "Thread <N>", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s)
    return s


def _is_system_frame(normalized: str) -> bool:
    low = normalized.lower()
    return any(tok in low for tok in _SYSTEM_FRAME_TOKENS)


def _extract_exception_type(lines: list[str], explicit: str = "") -> str:
    if explicit.strip():
        return explicit.strip().split(":", 1)[0][:60]
    for ln in lines[:3]:
        s = ln.strip()
        if not s or s.startswith("at ") or re.match(r"^\d+\s+", s):
            continue
        m = re.match(r"^(?:Exception|Error|Fatal)?\s*([A-Za-z0-9_.$]+(?:Error|Exception|Fault)?)", s)
        if m:
            tok = m.group(1)
            if any(k in tok for k in ("Error", "Exception", "SIG", "EXC_", "Panic", "Fault")):
                return tok[:60]
        return s.split(":", 1)[0][:60]
    return "UnknownCrash"


def normalize_stacktrace(
    stacktrace: str,
    platform: str = "auto",
) -> dict[str, Any]:
    """Normalize a raw mobile stacktrace into cleaned app/system frames."""
    if not isinstance(stacktrace, str) or not stacktrace.strip():
        raise ValueError("stacktrace must be a non-empty string")

    raw_lines = [ln.rstrip("\r") for ln in stacktrace.splitlines() if ln.strip()]
    plat = str(platform or "auto").strip().lower()
    if plat == "auto":
        plat = _detect_platform(stacktrace)

    exc_type = _extract_exception_type(raw_lines)
    frames: list[dict[str, Any]] = []
    app_frames: list[str] = []

    for ln in raw_lines:
        s = ln.strip()
        is_frame = (
            s.startswith("at ")
            or bool(re.match(r"^\d+\s+\S+", s))
            or s.startswith("#")
        )
        if not is_frame:
            continue
        norm = _strip_jitter(s)
        # Drop leading frame index numbers for stable hashing across wrapper depth
        norm_clean = re.sub(r"^(?:#?\d+\s+)", "", norm)
        is_sys = _is_system_frame(norm_clean)
        frames.append({"raw": s[:180], "normalized": norm_clean, "is_system": is_sys})
        if not is_sys:
            app_frames.append(norm_clean)

    return {
        "platform": plat,
        "exception_type": exc_type,
        "total_frames": len(frames),
        "app_frame_count": len(app_frames),
        "app_frames": app_frames,
        "frames": frames,
    }


def fingerprint_crash(
    stacktrace: str,
    exception_type: str = "",
    top_frames: int = 4,
) -> dict[str, Any]:
    """Compute a deterministic SHA-256 signature over exception + top app frames."""
    norm = normalize_stacktrace(stacktrace)
    exc = _extract_exception_type(stacktrace.splitlines(), explicit=exception_type)
    n_top = max(1, min(12, int(top_frames)))

    selected = norm["app_frames"][:n_top]
    if not selected:
        selected = [f["normalized"] for f in norm["frames"][:n_top]]

    sig_input = f"{exc}|" + "|".join(selected)
    digest = hashlib.sha256(sig_input.encode("utf-8")).hexdigest()
    return {
        "fingerprint": digest[:16],
        "full_sha256": digest,
        "platform": norm["platform"],
        "exception_type": exc,
        "culprit_frame": selected[0] if selected else "",
        "signature_frames": selected,
    }


def group_crash_events(
    events: list[dict[str, Any]],
    top_frames: int = 4,
) -> dict[str, Any]:
    """Cluster raw mobile crash events by normalized fingerprint."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")

    buckets: dict[str, dict[str, Any]] = {}
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            continue
        st = str(ev.get("stacktrace") or "").strip()
        if not st:
            continue
        fp_info = fingerprint_crash(
            st,
            exception_type=str(ev.get("exception_type") or ""),
            top_frames=top_frames,
        )
        fp = fp_info["fingerprint"]
        grp = buckets.get(fp)
        if grp is None:
            grp = {
                "fingerprint": fp,
                "platform": fp_info["platform"],
                "exception_type": fp_info["exception_type"],
                "culprit_frame": fp_info["culprit_frame"],
                "event_count": 0,
                "fatal_count": 0,
                "users": set(),
                "versions": set(),
                "sample_event_ids": [],
            }
            buckets[fp] = grp

        grp["event_count"] += 1
        if bool(ev.get("fatal", True)):
            grp["fatal_count"] += 1
        if ev.get("user_id"):
            grp["users"].add(str(ev["user_id"]))
        if ev.get("app_version"):
            grp["versions"].add(str(ev["app_version"]))
        ev_id = str(ev.get("event_id") or f"ev-{idx + 1}")
        if len(grp["sample_event_ids"]) < 3:
            grp["sample_event_ids"].append(ev_id)

    groups: list[dict[str, Any]] = []
    for grp in buckets.values():
        user_count = len(grp["users"])
        impact = grp["event_count"] * 1.0 + user_count * 2.5 + grp["fatal_count"] * 1.5
        groups.append(
            {
                "fingerprint": grp["fingerprint"],
                "platform": grp["platform"],
                "exception_type": grp["exception_type"],
                "culprit_frame": grp["culprit_frame"],
                "event_count": grp["event_count"],
                "fatal_count": grp["fatal_count"],
                "affected_users": user_count,
                "versions": sorted(grp["versions"]),
                "impact_score": round(impact, 2),
                "sample_event_ids": grp["sample_event_ids"],
            }
        )

    groups.sort(key=lambda g: (-g["impact_score"], -g["event_count"], g["fingerprint"]))
    total_events = sum(g["event_count"] for g in groups)
    dedup_ratio = round(1.0 - (len(groups) / total_events), 3) if total_events else 0.0
    return {
        "total_events": total_events,
        "group_count": len(groups),
        "dedup_ratio": dedup_ratio,
        "groups": groups,
    }


def render_triage_digest(
    events: list[dict[str, Any]],
    max_groups: int = 10,
) -> dict[str, Any]:
    """Render a concise Markdown crash triage digest from raw events."""
    grouped = group_crash_events(events)
    cap = max(1, min(50, int(max_groups)))
    shown = grouped["groups"][:cap]

    lines: list[str] = [
        "# Mobile Crash Triage Digest",
        "",
        f"- Total events: {grouped['total_events']}",
        f"- Unique groups: {grouped['group_count']} (dedup ratio: {grouped['dedup_ratio'] * 100:.1f}%)",
        "",
        "| Fingerprint | Platform | Exception | Events | Users | Impact | Versions | Culprit |",
        "| --- | --- | --- | ---: | ---: | ---: | --- | --- |",
    ]
    for g in shown:
        vers = ", ".join(g["versions"]) or "-"
        culprit = g["culprit_frame"].replace("|", "/")[:48]
        lines.append(
            f"| `{g['fingerprint']}` | {g['platform']} | {g['exception_type']} | "
            f"{g['event_count']} | {g['affected_users']} | {g['impact_score']} | {vers} | `{culprit}` |"
        )

    return {
        "total_events": grouped["total_events"],
        "group_count": grouped["group_count"],
        "shown_groups": len(shown),
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "normalize_stacktrace":
        return normalize_stacktrace(
            stacktrace=args["stacktrace"],
            platform=args.get("platform", "auto"),
        )
    if name == "fingerprint_crash":
        return fingerprint_crash(
            stacktrace=args["stacktrace"],
            exception_type=args.get("exception_type", ""),
            top_frames=args.get("top_frames", 4),
        )
    if name == "group_crash_events":
        return group_crash_events(
            events=args["events"],
            top_frames=args.get("top_frames", 4),
        )
    if name == "render_triage_digest":
        return render_triage_digest(
            events=args["events"],
            max_groups=args.get("max_groups", 10),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Stacktrace Normalizer & Crash Grouper CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
