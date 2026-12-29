"""Voiceover Script Revision & Pickup Tracker using pure Python stdlib."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-voice-script-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_voice_scripts",
        "description": "Diff two voiceover script revisions to produce pickup items, keep IDs, and duration delta.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_script": {"type": "string"},
                "new_script": {"type": "string"},
                "ignore_case": {"type": "boolean", "default": False},
                "ignore_punctuation": {"type": "boolean", "default": False},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
            },
            "required": ["old_script", "new_script"],
        },
    },
    {
        "name": "build_pickup_sheet",
        "description": "Generate a speaker-grouped Markdown studio pickup sheet from two script revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_script": {"type": "string"},
                "new_script": {"type": "string"},
                "title": {"type": "string", "default": "Studio Pickup Sheet"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
            },
            "required": ["old_script", "new_script"],
        },
    },
    {
        "name": "estimate_pickup_cost",
        "description": "Estimate pickup session time and cost based on changed/added script cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_script": {"type": "string"},
                "new_script": {"type": "string"},
                "rate_per_hour": {"type": "number", "default": 120.0},
                "retake_multiplier": {"type": "number", "default": 2.5},
                "setup_minutes": {"type": "number", "default": 15.0},
                "currency": {"type": "string", "default": "USD"},
            },
            "required": ["old_script", "new_script"],
        },
    },
    {
        "name": "verify_take_coverage",
        "description": "Compare recorded take IDs against a revised script to find missing pickups and stale takes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_script": {"type": "string"},
                "new_script": {"type": "string"},
                "recorded_take_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["old_script", "new_script", "recorded_take_ids"],
        },
    },
]


def _estimate_duration(text: str, en_wpm: float, zh_cpm: float) -> float:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text))
    punct = len(re.findall(r"[,.!?;:，。！？；：]", text)) * 0.12
    return round(max(0.4, (words / (en_wpm / 60.0)) + (cjk / (zh_cpm / 60.0)) + punct), 2)


def _normalize_compare(text: str, ignore_case: bool, ignore_punctuation: bool) -> str:
    out = re.sub(r"\s+", " ", text.strip())
    if ignore_punctuation:
        out = re.sub(r"[,.!?;:'\"()\[\]，。！？；：、“”‘’（）]", "", out)
        out = re.sub(r"\s+", " ", out).strip()
    if ignore_case:
        out = out.lower()
    return out


def _inline_word_diff(old_text: str, new_text: str) -> str:
    old_toks = old_text.split()
    new_toks = new_text.split()
    matcher = difflib.SequenceMatcher(a=old_toks, b=new_toks)
    parts: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            parts.extend(old_toks[i1:i2])
        elif tag == "delete":
            parts.append("~~" + " ".join(old_toks[i1:i2]) + "~~")
        elif tag == "insert":
            parts.append("**" + " ".join(new_toks[j1:j2]) + "**")
        else:
            parts.append("~~" + " ".join(old_toks[i1:i2]) + "~~ **" + " ".join(new_toks[j1:j2]) + "**")
    return " ".join(parts)


def _parse_script(script: str, en_wpm: float, zh_cpm: float) -> list[dict[str, Any]]:
    if not isinstance(script, str) or not script.strip():
        raise ValueError("Script must be a non-empty string.")
    id_speaker_pat = r"^\s*\[(?P<id>[A-Za-z0-9_\-\.]+)\]\s*(?P<speaker>[^:\uff1a\n]{1,32})\s*[:\uff1a]\s*(?P<text>.+)$"
    id_only_pat = r"^\s*\[(?P<id>[A-Za-z0-9_\-\.]+)\]\s*(?P<text>.+)$"
    speaker_pat = r"^\s*(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\-\s\u4e00-\u9fff]{0,24})\s*[:\uff1a]\s*(?P<text>.+)$"

    cues: list[dict[str, Any]] = []
    for raw in script.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        hit = re.match(id_speaker_pat, line)
        if hit:
            text = hit.group("text").strip()
            cues.append(
                {
                    "id": hit.group("id").strip(),
                    "explicit_id": True,
                    "speaker": hit.group("speaker").strip(),
                    "text": text,
                    "duration_sec": _estimate_duration(text, en_wpm, zh_cpm),
                }
            )
            continue
        hit = re.match(id_only_pat, line)
        if hit:
            text = hit.group("text").strip()
            cues.append(
                {
                    "id": hit.group("id").strip(),
                    "explicit_id": True,
                    "speaker": "Narrator",
                    "text": text,
                    "duration_sec": _estimate_duration(text, en_wpm, zh_cpm),
                }
            )
            continue
        hit = re.match(speaker_pat, line)
        if hit:
            text = hit.group("text").strip()
            cues.append(
                {
                    "id": f"L{len(cues) + 1:03d}",
                    "explicit_id": False,
                    "speaker": hit.group("speaker").strip(),
                    "text": text,
                    "duration_sec": _estimate_duration(text, en_wpm, zh_cpm),
                }
            )
            continue
        cues.append(
            {
                "id": f"L{len(cues) + 1:03d}",
                "explicit_id": False,
                "speaker": "Narrator",
                "text": line,
                "duration_sec": _estimate_duration(line, en_wpm, zh_cpm),
            }
        )
    if not cues:
        raise ValueError("No voiceover cues found in script.")
    return cues


def diff_voice_scripts(
    old_script: str,
    new_script: str,
    ignore_case: bool = False,
    ignore_punctuation: bool = False,
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
) -> dict[str, Any]:
    """Compare two voiceover script revisions and classify pickups vs kept takes."""
    old_cues = _parse_script(old_script, en_wpm, zh_cpm)
    new_cues = _parse_script(new_script, en_wpm, zh_cpm)
    use_id_mode = all(c["explicit_id"] for c in old_cues) and all(c["explicit_id"] for c in new_cues)

    pickups: list[dict[str, Any]] = []
    deleted: list[dict[str, Any]] = []
    unchanged_ids: list[str] = []

    if use_id_mode:
        old_map = {c["id"]: c for c in old_cues}
        new_map = {c["id"]: c for c in new_cues}
        for cue in new_cues:
            cid = cue["id"]
            if cid not in old_map:
                pickups.append(
                    {
                        "id": cid,
                        "action": "added",
                        "speaker": cue["speaker"],
                        "old_text": "",
                        "new_text": cue["text"],
                        "word_diff": "**" + cue["text"] + "**",
                        "duration_sec": cue["duration_sec"],
                    }
                )
            else:
                prev = old_map[cid]
                same_text = _normalize_compare(prev["text"], ignore_case, ignore_punctuation) == _normalize_compare(
                    cue["text"], ignore_case, ignore_punctuation
                )
                same_speaker = prev["speaker"] == cue["speaker"]
                if same_text and same_speaker:
                    unchanged_ids.append(cid)
                else:
                    pickups.append(
                        {
                            "id": cid,
                            "action": "modified" if same_speaker else "recast",
                            "speaker": cue["speaker"],
                            "old_text": prev["text"],
                            "new_text": cue["text"],
                            "word_diff": _inline_word_diff(prev["text"], cue["text"]),
                            "duration_sec": cue["duration_sec"],
                            "delta_sec": round(cue["duration_sec"] - prev["duration_sec"], 2),
                        }
                    )
        for cue in old_cues:
            if cue["id"] not in new_map:
                deleted.append(
                    {
                        "id": cue["id"],
                        "speaker": cue["speaker"],
                        "old_text": cue["text"],
                        "duration_sec": cue["duration_sec"],
                    }
                )
    else:
        old_norm = [_normalize_compare(f"{c['speaker']}: {c['text']}", ignore_case, ignore_punctuation) for c in old_cues]
        new_norm = [_normalize_compare(f"{c['speaker']}: {c['text']}", ignore_case, ignore_punctuation) for c in new_cues]
        matcher = difflib.SequenceMatcher(a=old_norm, b=new_norm)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                unchanged_ids.extend(c["id"] for c in old_cues[i1:i2])
            elif tag == "insert":
                for cue in new_cues[j1:j2]:
                    pickups.append(
                        {
                            "id": cue["id"],
                            "action": "added",
                            "speaker": cue["speaker"],
                            "old_text": "",
                            "new_text": cue["text"],
                            "word_diff": "**" + cue["text"] + "**",
                            "duration_sec": cue["duration_sec"],
                        }
                    )
            elif tag == "delete":
                for cue in old_cues[i1:i2]:
                    deleted.append(
                        {
                            "id": cue["id"],
                            "speaker": cue["speaker"],
                            "old_text": cue["text"],
                            "duration_sec": cue["duration_sec"],
                        }
                    )
            else:
                pair_len = min(i2 - i1, j2 - j1)
                for offset in range(pair_len):
                    prev, cue = old_cues[i1 + offset], new_cues[j1 + offset]
                    pickups.append(
                        {
                            "id": cue["id"],
                            "action": "modified",
                            "speaker": cue["speaker"],
                            "old_text": prev["text"],
                            "new_text": cue["text"],
                            "word_diff": _inline_word_diff(prev["text"], cue["text"]),
                            "duration_sec": cue["duration_sec"],
                            "delta_sec": round(cue["duration_sec"] - prev["duration_sec"], 2),
                        }
                    )
                for cue in new_cues[j1 + pair_len : j2]:
                    pickups.append(
                        {
                            "id": cue["id"],
                            "action": "added",
                            "speaker": cue["speaker"],
                            "old_text": "",
                            "new_text": cue["text"],
                            "word_diff": "**" + cue["text"] + "**",
                            "duration_sec": cue["duration_sec"],
                        }
                    )
                for cue in old_cues[i1 + pair_len : i2]:
                    deleted.append(
                        {
                            "id": cue["id"],
                            "speaker": cue["speaker"],
                            "old_text": cue["text"],
                            "duration_sec": cue["duration_sec"],
                        }
                    )

    old_total = round(sum(c["duration_sec"] for c in old_cues), 2)
    new_total = round(sum(c["duration_sec"] for c in new_cues), 2)
    pickup_sec = round(sum(p["duration_sec"] for p in pickups), 2)
    return {
        "mode": "cue_id" if use_id_mode else "sequence",
        "old_cue_count": len(old_cues),
        "new_cue_count": len(new_cues),
        "unchanged_count": len(unchanged_ids),
        "unchanged_take_ids": unchanged_ids,
        "pickup_count": len(pickups),
        "deleted_count": len(deleted),
        "old_duration_sec": old_total,
        "new_duration_sec": new_total,
        "delta_duration_sec": round(new_total - old_total, 2),
        "pickup_audio_sec": pickup_sec,
        "pickups": pickups,
        "deleted": deleted,
    }


def build_pickup_sheet(
    old_script: str,
    new_script: str,
    title: str = "Studio Pickup Sheet",
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
) -> dict[str, Any]:
    """Build a speaker-grouped Markdown pickup sheet for studio recording."""
    diff = diff_voice_scripts(old_script, new_script, en_wpm=en_wpm, zh_cpm=zh_cpm)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for p in diff["pickups"]:
        grouped.setdefault(p["speaker"], []).append(p)

    lines = [
        f"# {title}",
        "",
        f"- Pickups required: **{diff['pickup_count']}** ({diff['pickup_audio_sec']}s finished audio)",
        f"- Deleted cues: **{diff['deleted_count']}**",
        f"- Unchanged takes to keep: **{diff['unchanged_count']}**",
        f"- Runtime delta: **{diff['delta_duration_sec']:+.2f}s** ({diff['old_duration_sec']}s -> {diff['new_duration_sec']}s)",
        "",
    ]
    if not grouped:
        lines.append("No pickups needed. All recorded takes remain valid.")
    else:
        for speaker, items in sorted(grouped.items()):
            lines.append(f"## Speaker: {speaker} ({len(items)} cues)")
            lines.append("")
            for item in items:
                lines.append(f"- **[{item['id']}]** (`{item['action']}`, ~{item['duration_sec']}s): {item['word_diff']}")
            lines.append("")

    if diff["deleted"]:
        lines.append("## Dropped Cues (Do Not Use)")
        for d in diff["deleted"]:
            lines.append(f"- ~~[{d['id']}] {d['speaker']}: {d['old_text']}~~")
        lines.append("")

    return {
        "pickup_count": diff["pickup_count"],
        "speaker_count": len(grouped),
        "markdown": "\n".join(lines).strip() + "\n",
    }


def estimate_pickup_cost(
    old_script: str,
    new_script: str,
    rate_per_hour: float = 120.0,
    retake_multiplier: float = 2.5,
    setup_minutes: float = 15.0,
    currency: str = "USD",
) -> dict[str, Any]:
    """Estimate studio recording duration and cost for script pickups."""
    if rate_per_hour < 0 or retake_multiplier <= 0 or setup_minutes < 0:
        raise ValueError("Cost parameters must be non-negative (retake_multiplier > 0).")
    diff = diff_voice_scripts(old_script, new_script)
    if diff["pickup_count"] == 0:
        return {
            "pickup_count": 0,
            "billable_minutes": 0.0,
            "estimated_cost": 0.0,
            "currency": currency,
        }
    record_min = (diff["pickup_audio_sec"] / 60.0) * retake_multiplier
    total_min = setup_minutes + record_min
    cost = (total_min / 60.0) * rate_per_hour
    return {
        "pickup_count": diff["pickup_count"],
        "pickup_audio_sec": diff["pickup_audio_sec"],
        "recording_minutes": round(record_min, 2),
        "setup_minutes": round(setup_minutes, 2),
        "billable_minutes": round(total_min, 2),
        "estimated_cost": round(cost, 2),
        "currency": currency,
    }


def verify_take_coverage(
    old_script: str,
    new_script: str,
    recorded_take_ids: list[str],
) -> dict[str, Any]:
    """Audit recorded take IDs against the latest script to flag missing and stale takes."""
    diff = diff_voice_scripts(old_script, new_script)
    new_cues = _parse_script(new_script, 145.0, 230.0)
    recorded_set = {tid.strip() for tid in recorded_take_ids if tid.strip()}
    required_ids = {c["id"] for c in new_cues}
    pickup_ids = {p["id"] for p in diff["pickups"]}
    deleted_ids = {d["id"] for d in diff["deleted"]}

    missing_pickups = sorted(pickup_ids - recorded_set) if not diff["unchanged_take_ids"] else sorted(required_ids - recorded_set)
    needs_rerecord = sorted(p["id"] for p in diff["pickups"] if p["action"] in ("modified", "recast") and p["id"] in recorded_set)
    stale_takes = sorted(recorded_set & deleted_ids)
    extra_unknown = sorted(recorded_set - required_ids - deleted_ids)

    return {
        "required_cue_count": len(required_ids),
        "recorded_count": len(recorded_set),
        "missing_new_ids": missing_pickups,
        "stale_deleted_ids": stale_takes,
        "rerecord_candidates": needs_rerecord,
        "unknown_take_ids": extra_unknown,
        "ready_for_mix": not missing_pickups and not stale_takes,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for voice-script-diff."""
    args = arguments or {}
    if name == "diff_voice_scripts":
        return diff_voice_scripts(**args)
    if name == "build_pickup_sheet":
        return build_pickup_sheet(**args)
    if name == "estimate_pickup_cost":
        return estimate_pickup_cost(**args)
    if name == "verify_take_coverage":
        return verify_take_coverage(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Voiceover Script Revision & Pickup Tracker CLI")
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
