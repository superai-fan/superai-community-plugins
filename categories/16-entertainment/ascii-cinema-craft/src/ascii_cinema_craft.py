"""Pure-Python ASCII animation timeline compiler, transition generator, linter, and storyboard exporter."""

from __future__ import annotations

import argparse
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-ascii-cinema-craft"

FADE_RAMP = " .:-=+*#%@"
SUPPORTED_EFFECTS = ("cut", "wipe", "wipe_up", "fade", "scroll", "typewriter", "dissolve")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_transition",
        "description": "Generate intermediate ASCII frames between two scenes using wipe, fade, scroll, typewriter, or dissolve effects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_frame": {"type": "string", "description": "Starting ASCII frame text."},
                "to_frame": {"type": "string", "description": "Ending ASCII frame text."},
                "effect": {"type": "string", "enum": list(SUPPORTED_EFFECTS), "description": "Transition effect name."},
                "steps": {"type": "integer", "description": "Number of intermediate transition frames (default 5)."},
                "seed": {"type": "integer", "description": "Optional seed for deterministic dissolve transitions."},
            },
            "required": ["from_frame", "to_frame"],
        },
    },
    {
        "name": "compile_ascii_timeline",
        "description": "Compile a sequence of ASCII keyframes and optional transitions into a timed playback timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyframes": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {name, art, duration_ms, transition?: {effect, steps, duration_ms}}.",
                },
                "fps": {"type": "number", "description": "Target frames per second (default 10)."},
                "width": {"type": "integer", "description": "Optional fixed canvas width."},
                "height": {"type": "integer", "description": "Optional fixed canvas height."},
            },
            "required": ["keyframes"],
        },
    },
    {
        "name": "lint_ascii_canvas",
        "description": "Lint ASCII keyframes for inconsistent dimensions, unsafe control characters, overflow, and timing anomalies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "frames": {"type": "array", "items": {"type": "string"}, "description": "ASCII frame strings."},
                "max_width": {"type": "integer", "description": "Maximum allowed width (default 80)."},
                "max_height": {"type": "integer", "description": "Maximum allowed height (default 24)."},
                "fps": {"type": "number", "description": "Optional FPS value to validate."},
            },
            "required": ["frames"],
        },
    },
    {
        "name": "export_ascii_storyboard",
        "description": "Export compiled ASCII animation timeline to text storyboard, timing JSON, or asciicast v2 NDJSON format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyframes": {"type": "array", "items": {"type": "object"}, "description": "Keyframe list."},
                "title": {"type": "string", "description": "Animation title."},
                "format": {"type": "string", "enum": ["storyboard", "timing_json", "asciicast"], "description": "Output format."},
                "fps": {"type": "number", "description": "Target FPS (default 10)."},
            },
            "required": ["keyframes"],
        },
    },
]


def _to_grid(art: str, width: int | None = None, height: int | None = None) -> list[str]:
    lines = art.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    target_w = width if width is not None else max((len(ln) for ln in lines), default=0)
    target_h = height if height is not None else len(lines)
    padded = [ln.ljust(target_w)[:target_w] for ln in lines[:target_h]]
    while len(padded) < target_h:
        padded.append(" " * target_w)
    return padded


def _match_canvases(
    a_art: str,
    b_art: str,
    width: int | None = None,
    height: int | None = None,
) -> tuple[list[str], list[str], int, int]:
    la = a_art.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lb = b_art.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    w = width if width is not None else max(max((len(x) for x in la), default=0), max((len(x) for x in lb), default=0))
    h = height if height is not None else max(len(la), len(lb))
    return _to_grid(a_art, w, h), _to_grid(b_art, w, h), w, h


def _fade_char(ch: str, brightness: float) -> str:
    if ch == " ":
        return " "
    if brightness >= 0.85:
        return ch
    idx = int(max(0.0, min(1.0, brightness)) * (len(FADE_RAMP) - 1))
    return FADE_RAMP[idx]


def render_transition(
    from_frame: str,
    to_frame: str,
    effect: str = "wipe",
    steps: int = 5,
    seed: int | None = 42,
    width: int | None = None,
    height: int | None = None,
) -> dict[str, Any]:
    """Generate intermediate ASCII transition frames between two scenes."""
    eff = effect.strip().lower()
    if eff not in SUPPORTED_EFFECTS:
        raise ValueError(f"Unsupported effect {effect!r}. Supported: {', '.join(SUPPORTED_EFFECTS)}")
    if steps < 1 or steps > 60:
        raise ValueError("steps must be between 1 and 60.")
    a_grid, b_grid, w, h = _match_canvases(from_frame, to_frame, width=width, height=height)
    frames: list[str] = []
    if eff == "cut" or w == 0 or h == 0:
        frames.append("\n".join(b_grid))
    elif eff == "wipe":
        for step in range(1, steps + 1):
            split_col = round((step / steps) * w)
            rows = [b_grid[r][:split_col] + a_grid[r][split_col:] for r in range(h)]
            frames.append("\n".join(rows))
    elif eff == "wipe_up":
        for step in range(1, steps + 1):
            split_row = round((step / steps) * h)
            rows = [b_grid[r] if r >= h - split_row else a_grid[r] for r in range(h)]
            frames.append("\n".join(rows))
    elif eff == "fade":
        for step in range(1, steps + 1):
            t = step / steps
            if t < 0.5:
                bright = 1.0 - (t * 2.0)
                rows = ["".join(_fade_char(ch, bright) for ch in row) for row in a_grid]
            else:
                bright = (t - 0.5) * 2.0
                rows = ["".join(_fade_char(ch, bright) for ch in row) for row in b_grid]
            frames.append("\n".join(rows))
    elif eff == "scroll":
        for step in range(1, steps + 1):
            offset = round((step / steps) * w)
            rows = [(a_grid[r][offset:] + b_grid[r][:offset]).ljust(w)[:w] for r in range(h)]
            frames.append("\n".join(rows))
    elif eff == "typewriter":
        total = h * w
        for step in range(1, steps + 1):
            reveal = round((step / steps) * total)
            rows: list[str] = []
            idx = 0
            for r in range(h):
                chars: list[str] = []
                for c in range(w):
                    chars.append(b_grid[r][c] if idx < reveal else " ")
                    idx += 1
                rows.append("".join(chars))
            frames.append("\n".join(rows))
    elif eff == "dissolve":
        coords = [(r, c) for r in range(h) for c in range(w)]
        rng = random.Random(seed)
        rng.shuffle(coords)
        total = len(coords)
        for step in range(1, steps + 1):
            cutoff = round((step / steps) * total)
            flipped = set(coords[:cutoff])
            rows = [
                "".join(b_grid[r][c] if (r, c) in flipped else a_grid[r][c] for c in range(w))
                for r in range(h)
            ]
            frames.append("\n".join(rows))
    return {
        "effect": eff,
        "steps": steps,
        "width": w,
        "height": h,
        "frame_count": len(frames),
        "frames": frames,
    }


def compile_ascii_timeline(
    keyframes: list[dict[str, Any]],
    fps: float = 10.0,
    width: int | None = None,
    height: int | None = None,
) -> dict[str, Any]:
    """Compile keyframes and transition specs into a normalized playback timeline."""
    if not keyframes:
        raise ValueError("keyframes list cannot be empty.")
    if fps <= 0 or fps > 120:
        raise ValueError("fps must be in (0, 120].")
    normalized_arts = [str(kf.get("art", "")).replace("\r\n", "\n").replace("\r", "\n") for kf in keyframes]
    canvas_w = width if width is not None else max(
        (max((len(ln) for ln in art.split("\n")), default=0) for art in normalized_arts),
        default=0,
    )
    canvas_h = height if height is not None else max(
        (len(art.split("\n")) for art in normalized_arts),
        default=0,
    )
    default_step_ms = max(16, int(round(1000.0 / fps)))
    timeline: list[dict[str, Any]] = []
    cursor_ms = 0
    for idx, kf in enumerate(keyframes):
        name = str(kf.get("name", f"frame_{idx + 1}"))
        duration_ms = int(kf.get("duration_ms", default_step_ms * 3))
        if duration_ms <= 0:
            raise ValueError(f"Keyframe '{name}' duration_ms must be > 0.")
        art = "\n".join(_to_grid(normalized_arts[idx], canvas_w, canvas_h))
        trans = kf.get("transition")
        if idx > 0 and isinstance(trans, dict):
            eff = str(trans.get("effect", "cut"))
            steps = int(trans.get("steps", 4))
            trans_ms = int(trans.get("duration_ms", steps * default_step_ms))
            per_step_ms = max(1, trans_ms // max(1, steps))
            prev_art = "\n".join(_to_grid(normalized_arts[idx - 1], canvas_w, canvas_h))
            trans_res = render_transition(
                from_frame=prev_art,
                to_frame=art,
                effect=eff,
                steps=steps,
                seed=trans.get("seed", 42 + idx),
                width=canvas_w,
                height=canvas_h,
            )
            for s_idx, f_art in enumerate(trans_res["frames"], start=1):
                timeline.append(
                    {
                        "index": len(timeline),
                        "kind": "transition",
                        "label": f"{name}:transition:{eff}:{s_idx}",
                        "start_ms": cursor_ms,
                        "duration_ms": per_step_ms,
                        "art": f_art,
                    }
                )
                cursor_ms += per_step_ms
        timeline.append(
            {
                "index": len(timeline),
                "kind": "keyframe",
                "label": name,
                "start_ms": cursor_ms,
                "duration_ms": duration_ms,
                "art": art,
            }
        )
        cursor_ms += duration_ms
    return {
        "fps": fps,
        "width": canvas_w,
        "height": canvas_h,
        "keyframe_count": len(keyframes),
        "total_frames": len(timeline),
        "total_duration_ms": cursor_ms,
        "timeline": timeline,
    }


def lint_ascii_canvas(
    frames: list[str],
    max_width: int = 80,
    max_height: int = 24,
    fps: float | None = None,
) -> dict[str, Any]:
    """Audit ASCII frames for dimension mismatches, unsafe control chars, and overflow."""
    if not frames:
        raise ValueError("frames list cannot be empty.")
    issues: list[dict[str, Any]] = []
    dims: list[tuple[int, int]] = []
    non_ascii_count = 0
    for idx, raw in enumerate(frames):
        lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        h = len(lines)
        w = max((len(ln) for ln in lines), default=0)
        dims.append((w, h))
        if w > max_width:
            issues.append({"severity": "warning", "code": "width_overflow", "frame": idx, "message": f"Frame {idx} width {w} exceeds max_width {max_width}."})
        if h > max_height:
            issues.append({"severity": "warning", "code": "height_overflow", "frame": idx, "message": f"Frame {idx} height {h} exceeds max_height {max_height}."})
        for r, ln in enumerate(lines):
            for c, ch in enumerate(ln):
                code = ord(ch)
                if code == 27:
                    issues.append({"severity": "error", "code": "ansi_escape", "frame": idx, "message": f"Frame {idx} row {r} col {c} contains raw ANSI ESC byte."})
                elif code < 32 and ch not in ("\t",):
                    issues.append({"severity": "error", "code": "control_char", "frame": idx, "message": f"Frame {idx} row {r} col {c} contains control char 0x{code:02x}."})
                elif code == 127:
                    issues.append({"severity": "error", "code": "del_char", "frame": idx, "message": f"Frame {idx} row {r} col {c} contains DEL byte."})
                elif code > 126:
                    non_ascii_count += 1
    unique_dims = sorted(set(dims))
    if len(unique_dims) > 1:
        issues.append({"severity": "warning", "code": "inconsistent_dimensions", "frame": -1, "message": f"Frames have inconsistent dimensions: {unique_dims}."})
    if non_ascii_count > 0:
        issues.append({"severity": "info", "code": "non_ascii_glyphs", "frame": -1, "message": f"Detected {non_ascii_count} non-ASCII glyphs (may have variable terminal width)."})
    if fps is not None:
        if fps <= 0:
            issues.append({"severity": "error", "code": "invalid_fps", "frame": -1, "message": f"FPS must be positive, got {fps}."})
        elif fps > 30:
            issues.append({"severity": "warning", "code": "high_fps", "frame": -1, "message": f"FPS {fps} is high for text terminals (>30)."})
    has_errors = any(i["severity"] == "error" for i in issues)
    return {
        "valid": not has_errors,
        "frame_count": len(frames),
        "dimensions": unique_dims,
        "max_detected_width": max(w for w, _ in dims),
        "max_detected_height": max(h for _, h in dims),
        "issues": issues,
    }


def export_ascii_storyboard(
    keyframes: list[dict[str, Any]],
    title: str = "ASCII Animation",
    format: str = "storyboard",
    fps: float = 10.0,
) -> dict[str, Any]:
    """Export compiled ASCII animation as storyboard text, timing JSON, or asciicast v2 NDJSON."""
    compiled = compile_ascii_timeline(keyframes, fps=fps)
    fmt = format.strip().lower()
    if fmt == "storyboard":
        border = "=" * max(20, compiled["width"] + 4)
        chunks = [
            f"TITLE: {title}",
            f"CANVAS: {compiled['width']}x{compiled['height']} | FPS: {fps} | FRAMES: {compiled['total_frames']} | DURATION: {compiled['total_duration_ms']}ms",
            border,
        ]
        for item in compiled["timeline"]:
            chunks.append(f"[{item['index']:03d}] {item['label']} ({item['start_ms']}ms +{item['duration_ms']}ms)")
            for ln in item["art"].split("\n"):
                chunks.append(f"| {ln} |")
            chunks.append("-" * max(20, compiled["width"] + 4))
        output = "\n".join(chunks)
    elif fmt == "timing_json":
        output = json.dumps({"title": title, **compiled}, ensure_ascii=False, indent=2)
    elif fmt == "asciicast":
        header = {
            "version": 2,
            "width": max(1, compiled["width"]),
            "height": max(1, compiled["height"]),
            "title": title,
            "duration": round(compiled["total_duration_ms"] / 1000.0, 3),
        }
        lines = [json.dumps(header, ensure_ascii=False)]
        for item in compiled["timeline"]:
            ts = round(item["start_ms"] / 1000.0, 3)
            payload = "\x1b[2J\x1b[H" + item["art"].replace("\n", "\r\n")
            lines.append(json.dumps([ts, "o", payload], ensure_ascii=False))
        output = "\n".join(lines)
    else:
        raise ValueError(f"Unsupported format {format!r}. Choose storyboard, timing_json, or asciicast.")
    return {
        "title": title,
        "format": fmt,
        "total_frames": compiled["total_frames"],
        "total_duration_ms": compiled["total_duration_ms"],
        "output": output,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding ASCII cinema function."""
    args = arguments or {}
    if name == "render_transition":
        return render_transition(
            from_frame=str(args["from_frame"]),
            to_frame=str(args["to_frame"]),
            effect=str(args.get("effect", "wipe")),
            steps=int(args.get("steps", 5)),
            seed=args.get("seed", 42),
            width=args.get("width"),
            height=args.get("height"),
        )
    if name == "compile_ascii_timeline":
        return compile_ascii_timeline(
            keyframes=list(args["keyframes"]),
            fps=float(args.get("fps", 10.0)),
            width=args.get("width"),
            height=args.get("height"),
        )
    if name == "lint_ascii_canvas":
        return lint_ascii_canvas(
            frames=list(args["frames"]),
            max_width=int(args.get("max_width", 80)),
            max_height=int(args.get("max_height", 24)),
            fps=args.get("fps"),
        )
    if name == "export_ascii_storyboard":
        return export_ascii_storyboard(
            keyframes=list(args["keyframes"]),
            title=str(args.get("title", "ASCII Animation")),
            format=str(args.get("format", "storyboard")),
            fps=float(args.get("fps", 10.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ASCII Animation & Storyboard Craft CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
