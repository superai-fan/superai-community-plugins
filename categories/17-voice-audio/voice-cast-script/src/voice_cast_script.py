"""Multi-Speaker Audio Drama Script Compiler using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-voice-cast-script"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_drama_script",
        "description": "Parse Fountain/Markdown multi-speaker audio drama scripts into scenes, SFX, and dialogue cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
            },
            "required": ["script"],
        },
    },
    {
        "name": "validate_cast_roster",
        "description": "Validate script characters against a character -> voice actor roster mapping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "cast_roster": {"type": "object", "description": "Mapping of CHARACTER -> actor name."},
            },
            "required": ["script", "cast_roster"],
        },
    },
    {
        "name": "compute_character_stats",
        "description": "Compute line counts, word/CJK counts, duration, talk share, and scene appearances per character.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
            },
            "required": ["script"],
        },
    },
    {
        "name": "build_actor_cue_sheet",
        "description": "Build a Markdown cue sheet for a target character with preceding cue-in lines and SFX context.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "character": {"type": "string"},
                "actor_name": {"type": "string", "default": ""},
                "include_cue_in": {"type": "boolean", "default": True},
            },
            "required": ["script", "character"],
        },
    },
]


def _norm_char(name: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", name)
    return re.sub(r"\s+", " ", cleaned).strip().upper()


def _count_units(text: str) -> tuple[int, int]:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text))
    return words, cjk


def _estimate_sec(text: str, en_wpm: float, zh_cpm: float) -> float:
    words, cjk = _count_units(text)
    punct = len(re.findall(r"[,.!?;:，。！？；：]", text)) * 0.14
    return round(max(0.5, (words / (en_wpm / 60.0)) + (cjk / (zh_cpm / 60.0)) + punct), 2)


def parse_drama_script(
    script: str,
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
) -> dict[str, Any]:
    """Parse Fountain or Markdown dialogue script into structured scenes, SFX, and lines."""
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    scene_pat = r"^(?:#{1,3}\s+|(?:INT|EXT|INT\./EXT|SCENE)\b[.:\s-]+)(.+)$"
    sfx_pat = r"^\[(?:SFX|SOUND|MUSIC|AMBIENCE)\s*[:\uff1a]\s*(.+?)\]$"
    inline_dial_pat = r"^(?:\*\*)?([A-Za-z\u4e00-\u9fff][A-Za-z0-9_\-\s\u4e00-\u9fff]{0,28})(?:\*\*)?\s*[:\uff1a]\s*(?:\(([^)]+)\)\s*)?(.+)$"
    fountain_char_pat = r"^([A-Z][A-Z0-9_\-\s]{1,28})(?:\s*\(([^)]+)\))?$"

    scenes: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    sfx_cues: list[dict[str, Any]] = []
    current_scene = "Scene 1"
    pending_char: str | None = None
    pending_dir: str = ""
    cue_index = 0

    for raw in script.splitlines():
        line = raw.strip()
        if not line:
            pending_char = None
            pending_dir = ""
            continue
        scene_hit = re.match(scene_pat, line, flags=re.IGNORECASE)
        if scene_hit and not re.match(r"^(?:INT|EXT)\b", line) or re.match(r"^(?:INT\.|EXT\.|INT\./EXT\.|SCENE\s+\d+)", line, flags=re.IGNORECASE):
            if scene_hit:
                current_scene = line.lstrip("#").strip()
                scenes.append({"index": len(scenes) + 1, "heading": current_scene})
                pending_char = None
                pending_dir = ""
                continue
        sfx_hit = re.match(sfx_pat, line, flags=re.IGNORECASE)
        if sfx_hit:
            sfx_entry = {"scene": current_scene, "kind": "sfx", "cue": sfx_hit.group(1).strip()}
            sfx_cues.append(sfx_entry)
            events.append(sfx_entry)
            continue
        inline_hit = re.match(inline_dial_pat, line)
        if inline_hit:
            char = _norm_char(inline_hit.group(1))
            direction = (inline_hit.group(2) or "").strip()
            text = inline_hit.group(3).strip()
            cue_index += 1
            words, cjk = _count_units(text)
            events.append(
                {
                    "index": cue_index,
                    "kind": "dialogue",
                    "scene": current_scene,
                    "character": char,
                    "direction": direction,
                    "text": text,
                    "word_count": words,
                    "cjk_char_count": cjk,
                    "duration_sec": _estimate_sec(text, en_wpm, zh_cpm),
                }
            )
            pending_char = None
            pending_dir = ""
            continue
        if pending_char is not None:
            if line.startswith("(") and line.endswith(")"):
                pending_dir = line[1:-1].strip()
                continue
            cue_index += 1
            words, cjk = _count_units(line)
            events.append(
                {
                    "index": cue_index,
                    "kind": "dialogue",
                    "scene": current_scene,
                    "character": pending_char,
                    "direction": pending_dir,
                    "text": line,
                    "word_count": words,
                    "cjk_char_count": cjk,
                    "duration_sec": _estimate_sec(line, en_wpm, zh_cpm),
                }
            )
            pending_dir = ""
            continue
        f_hit = re.match(fountain_char_pat, line)
        if f_hit and not line.endswith((".", "!", "?")):
            pending_char = _norm_char(f_hit.group(1))
            pending_dir = (f_hit.group(2) or "").strip()
            continue

    dialogue = [ev for ev in events if ev["kind"] == "dialogue"]
    if not dialogue:
        raise ValueError("No dialogue lines could be parsed from script.")
    total_sec = round(sum(ev["duration_sec"] for ev in dialogue) + len(sfx_cues) * 1.5, 2)
    return {
        "scene_count": len(scenes) or 1,
        "scenes": scenes or [{"index": 1, "heading": current_scene}],
        "sfx_count": len(sfx_cues),
        "dialogue_count": len(dialogue),
        "character_count": len({ev["character"] for ev in dialogue}),
        "total_duration_sec": total_sec,
        "events": events,
    }


def validate_cast_roster(
    script: str,
    cast_roster: dict[str, str],
) -> dict[str, Any]:
    """Validate script speaking characters against a character -> voice actor roster."""
    parsed = parse_drama_script(script)
    script_chars = sorted({ev["character"] for ev in parsed["events"] if ev["kind"] == "dialogue"})
    norm_roster = {_norm_char(k): str(v).strip() for k, v in cast_roster.items()}

    missing_from_roster = [c for c in script_chars if c not in norm_roster]
    unassigned_actors = [c for c in script_chars if c in norm_roster and not norm_roster[c]]
    unused_roster = sorted(c for c in norm_roster.keys() if c not in script_chars)

    issues: list[dict[str, str]] = []
    for c in missing_from_roster:
        issues.append({"severity": "error", "code": "unlisted_character", "detail": c})
    for c in unassigned_actors:
        issues.append({"severity": "error", "code": "unassigned_actor", "detail": c})
    for c in unused_roster:
        issues.append({"severity": "warning", "code": "unused_cast_entry", "detail": c})

    return {
        "script_character_count": len(script_chars),
        "roster_count": len(norm_roster),
        "missing_from_roster": missing_from_roster,
        "unassigned_actors": unassigned_actors,
        "unused_roster": unused_roster,
        "passed": not missing_from_roster and not unassigned_actors,
        "issues": issues,
    }


def compute_character_stats(
    script: str,
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
) -> dict[str, Any]:
    """Compute per-character dialogue lines, words/CJK chars, duration, share, and scenes."""
    parsed = parse_drama_script(script, en_wpm=en_wpm, zh_cpm=zh_cpm)
    buckets: dict[str, dict[str, Any]] = {}
    for ev in parsed["events"]:
        if ev["kind"] != "dialogue":
            continue
        char = ev["character"]
        entry = buckets.setdefault(
            char,
            {
                "character": char,
                "lines": 0,
                "word_count": 0,
                "cjk_char_count": 0,
                "duration_sec": 0.0,
                "scenes": set(),
            },
        )
        entry["lines"] += 1
        entry["word_count"] += ev["word_count"]
        entry["cjk_char_count"] += ev["cjk_char_count"]
        entry["duration_sec"] += ev["duration_sec"]
        entry["scenes"].add(ev["scene"])

    total_dur = sum(v["duration_sec"] for v in buckets.values())
    ranked: list[dict[str, Any]] = []
    for data in buckets.values():
        share = (data["duration_sec"] / total_dur * 100.0) if total_dur > 0 else 0.0
        ranked.append(
            {
                "character": data["character"],
                "lines": data["lines"],
                "word_count": data["word_count"],
                "cjk_char_count": data["cjk_char_count"],
                "duration_sec": round(data["duration_sec"], 2),
                "talk_share_pct": round(share, 2),
                "scene_count": len(data["scenes"]),
            }
        )
    ranked.sort(key=lambda item: item["duration_sec"], reverse=True)
    return {
        "character_count": len(ranked),
        "total_dialogue_sec": round(total_dur, 2),
        "characters": ranked,
    }


def build_actor_cue_sheet(
    script: str,
    character: str,
    actor_name: str = "",
    include_cue_in: bool = True,
) -> dict[str, Any]:
    """Generate a Markdown recording cue sheet for a single character."""
    target = _norm_char(character)
    parsed = parse_drama_script(script)
    events = parsed["events"]
    lines: list[str] = [
        f"# Cue Sheet: {target}" + (f" ({actor_name})" if actor_name else ""),
        "",
    ]
    matched = 0
    total_sec = 0.0
    last_scene = ""
    prev_dialogue: dict[str, Any] | None = None

    for ev in events:
        if ev["kind"] == "sfx":
            if ev["scene"] == last_scene:
                lines.append(f"_SFX: {ev['cue']}_")
            continue
        if ev["character"] == target:
            matched += 1
            total_sec += ev["duration_sec"]
            if ev["scene"] != last_scene:
                lines.append(f"\n## {ev['scene']}\n")
                last_scene = ev["scene"]
            if include_cue_in and prev_dialogue is not None and prev_dialogue["character"] != target:
                lines.append(f"> Cue-in ({prev_dialogue['character']}): {prev_dialogue['text']}")
            dir_note = f" _({ev['direction']})_" if ev["direction"] else ""
            lines.append(f"- **#{ev['index']}**{dir_note}: {ev['text']}")
        prev_dialogue = ev

    if matched == 0:
        raise ValueError(f"Character '{character}' not found in script.")
    return {
        "character": target,
        "actor_name": actor_name,
        "cue_count": matched,
        "estimated_duration_sec": round(total_sec, 2),
        "markdown": "\n".join(lines).strip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for voice-cast-script."""
    args = arguments or {}
    if name == "parse_drama_script":
        return parse_drama_script(**args)
    if name == "validate_cast_roster":
        return validate_cast_roster(**args)
    if name == "compute_character_stats":
        return compute_character_stats(**args)
    if name == "build_actor_cue_sheet":
        return build_actor_cue_sheet(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Speaker Audio Drama Script Compiler CLI")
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
