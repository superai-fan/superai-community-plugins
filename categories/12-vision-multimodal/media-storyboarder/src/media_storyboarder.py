"""Pure-Python 3.12 stdlib script-to-storyboard planner & exporter."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-media-storyboarder"

_ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    "16:9": (16, 9),
    "9:16": (9, 16),
    "4:3": (4, 3),
    "1:1": (1, 1),
}
_SCENE_HEADER_RE = re.compile(r"^(?:#{1,3}\s+(.+)|(INT\.|EXT\.|场景\s*\d*[:：]?)\s*(.+))$", re.IGNORECASE)
_DIALOGUE_RE = re.compile(r"^([A-Za-z0-9_\u4e00-\u9fff ]{1,24})\s*[:：]\s*(.+)$")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_storyboard",
        "description": "Parse a script into storyboard shots with durations, framing, aspect ratio, and pacing metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Script text with optional scene headers and dialogue."},
                "aspect_ratio": {"type": "string", "description": "Target ratio: 16:9, 9:16, 4:3, or 1:1 (default 16:9)."},
                "wpm": {"type": "integer", "description": "Estimated speaking pace in words per minute (default 140)."},
            },
            "required": ["script"],
            "additionalProperties": False,
        },
    },
    {
        "name": "export_storyboard",
        "description": "Export a storyboard as json, markdown, or standalone svg grid.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Script text."},
                "format": {"type": "string", "description": "Export format: json, markdown, or svg (default markdown)."},
                "aspect_ratio": {"type": "string", "description": "Target ratio: 16:9, 9:16, 4:3, or 1:1 (default 16:9)."},
                "wpm": {"type": "integer", "description": "Estimated speaking pace in words per minute (default 140)."},
            },
            "required": ["script"],
            "additionalProperties": False,
        },
    },
]


def _estimate_duration(text: str, wpm: int) -> float:
    cjk_chars = len(_CJK_RE.findall(text))
    latin_words = len(re.findall(r"[A-Za-z0-9]+", text))
    # Assume CJK speaking speed ~3.5 chars/sec scaled from wpm/140
    scale = wpm / 140.0
    seconds = (latin_words / (wpm / 60.0)) + (cjk_chars / (3.5 * scale))
    return round(max(2.0, seconds), 1)


def _suggest_framing(shot_in_scene: int, has_dialogue: bool) -> str:
    if shot_in_scene == 1:
        return "wide"
    if has_dialogue:
        return "medium" if shot_in_scene % 2 == 0 else "close-up"
    return "medium"


def plan_storyboard(
    script: str,
    *,
    aspect_ratio: str = "16:9",
    wpm: int = 140,
) -> dict[str, Any]:
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string")
    if aspect_ratio not in _ASPECT_RATIOS:
        raise ValueError(f"Unsupported aspect_ratio {aspect_ratio!r}; expected {sorted(_ASPECT_RATIOS)}")
    if not (60 <= wpm <= 300):
        raise ValueError("wpm must be between 60 and 300")

    current_scene = "Scene 1"
    shot_in_scene = 0
    shots: list[dict[str, Any]] = []
    elapsed = 0.0

    for raw in script.splitlines():
        line = raw.strip()
        if not line:
            continue
        sm = _SCENE_HEADER_RE.match(line)
        if sm:
            current_scene = (sm.group(1) or f"{sm.group(2)} {sm.group(3)}").strip()
            shot_in_scene = 0
            continue

        shot_in_scene += 1
        dm = _DIALOGUE_RE.match(line)
        if dm:
            speaker, content = dm.group(1).strip(), dm.group(2).strip()
            has_dialogue = True
        else:
            speaker, content = "", line
            has_dialogue = False

        duration = _estimate_duration(content, wpm)
        start = round(elapsed, 1)
        end = round(elapsed + duration, 1)
        elapsed = end
        shots.append({
            "shot_id": f"S{len(shots) + 1:02d}",
            "scene": current_scene,
            "speaker": speaker,
            "text": content,
            "framing": _suggest_framing(shot_in_scene, has_dialogue),
            "duration_sec": duration,
            "timecode_start": start,
            "timecode_end": end,
        })

    if not shots:
        raise ValueError("Script contains no actionable shots")

    total_sec = round(elapsed, 1)
    asl = round(total_sec / len(shots), 2)
    pacing = "brisk" if asl < 3.5 else ("balanced" if asl <= 7.0 else "contemplative")

    return {
        "aspect_ratio": aspect_ratio,
        "shot_count": len(shots),
        "total_duration_sec": total_sec,
        "avg_shot_length_sec": asl,
        "pacing": pacing,
        "shots": shots,
    }


def _render_markdown(plan: dict[str, Any]) -> str:
    lines = [
        f"# Storyboard ({plan['aspect_ratio']})",
        "",
        f"- Shots: {plan['shot_count']} | Total: {plan['total_duration_sec']}s | ASL: {plan['avg_shot_length_sec']}s | Pacing: `{plan['pacing']}`",
        "",
        "| Shot | Scene | Framing | Duration | Timecode | Speaker | Line |",
        "|---|---|---|---:|---|---|---|",
    ]
    for s in plan["shots"]:
        text = s["text"].replace("|", "/")
        lines.append(
            f"| {s['shot_id']} | {s['scene']} | {s['framing']} | {s['duration_sec']}s | "
            f"{s['timecode_start']}-{s['timecode_end']}s | {s['speaker'] or '—'} | {text} |"
        )
    return "\n".join(lines)


def _render_svg_grid(plan: dict[str, Any]) -> str:
    rw, rh = _ASPECT_RATIOS[plan["aspect_ratio"]]
    frame_w = 192
    frame_h = int(round(frame_w * (rh / rw)))
    card_h = frame_h + 44
    cols = min(3, max(1, len(plan["shots"])))
    rows = math.ceil(len(plan["shots"]) / cols)
    gap, pad = 18, 24
    width = pad * 2 + cols * frame_w + (cols - 1) * gap
    height = pad * 2 + rows * card_h + (rows - 1) * gap + 28

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="#f8fafc"/>',
        f'<text x="{pad}" y="{pad + 14}" fill="#0f172a" font-family="system-ui,sans-serif" '
        f'font-size="14" font-weight="600">Storyboard {plan["aspect_ratio"]} · {plan["shot_count"]} shots · '
        f'{plan["total_duration_sec"]}s ({plan["pacing"]})</text>',
    ]
    for idx, s in enumerate(plan["shots"]):
        c = idx % cols
        r = idx // cols
        x = pad + c * (frame_w + gap)
        y = pad + 28 + r * (card_h + gap)
        snippet = s["text"][:26] + ("..." if len(s["text"]) > 26 else "")
        parts.append(
            f'<rect x="{x}" y="{y}" width="{frame_w}" height="{frame_h}" rx="6" '
            f'fill="#e2e8f0" stroke="#334155" stroke-width="1.5"/>'
            f'<text x="{x + 8}" y="{y + 18}" fill="#1e293b" font-family="monospace" font-size="11">'
            f'{html.escape(s["shot_id"])} · {html.escape(s["framing"])} · {s["duration_sec"]}s</text>'
            f'<text x="{x + 8}" y="{y + frame_h / 2 + 4:.1f}" fill="#334155" '
            f'font-family="system-ui,sans-serif" font-size="11">{html.escape(snippet)}</text>'
            f'<text x="{x + 4}" y="{y + frame_h + 16}" fill="#0f172a" '
            f'font-family="system-ui,sans-serif" font-size="11">{html.escape(s["scene"][:28])}</text>'
            f'<text x="{x + 4}" y="{y + frame_h + 32}" fill="#64748b" '
            f'font-family="monospace" font-size="10">{s["timecode_start"]}s - {s["timecode_end"]}s</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def export_storyboard(
    script: str,
    *,
    fmt: str = "markdown",
    aspect_ratio: str = "16:9",
    wpm: int = 140,
) -> dict[str, Any]:
    plan = plan_storyboard(script, aspect_ratio=aspect_ratio, wpm=wpm)
    norm_fmt = fmt.strip().lower()
    if norm_fmt == "json":
        content = json.dumps(plan, ensure_ascii=False, indent=2)
    elif norm_fmt == "markdown":
        content = _render_markdown(plan)
    elif norm_fmt == "svg":
        content = _render_svg_grid(plan)
    else:
        raise ValueError(f"Unsupported format {fmt!r}; expected json, markdown, or svg")
    return {
        "format": norm_fmt,
        "content": content,
        "shot_count": plan["shot_count"],
        "total_duration_sec": plan["total_duration_sec"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "plan_storyboard":
            return {
                "ok": True,
                "result": plan_storyboard(
                    args["script"],
                    aspect_ratio=str(args.get("aspect_ratio", "16:9")),
                    wpm=int(args.get("wpm", 140)),
                ),
            }
        if tool_name == "export_storyboard":
            return {
                "ok": True,
                "result": export_storyboard(
                    args["script"],
                    fmt=str(args.get("format", "markdown")),
                    aspect_ratio=str(args.get("aspect_ratio", "16:9")),
                    wpm=int(args.get("wpm", 140)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Media Storyboarder CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Either --list-tools or --tool is required")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    result = handle_tool(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
