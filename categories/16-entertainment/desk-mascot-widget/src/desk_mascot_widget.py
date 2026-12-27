"""Pure-Python desk mascot state machine, Pomodoro tie-in, bilingual quips & SVG avatar."""

from __future__ import annotations

import argparse
import html
import json
import random
from typing import Any

PLUGIN_ID = "superai-desk-mascot-widget"

MOODS: tuple[str, ...] = ("idle", "focus", "happy", "sleep", "stretch")
EVENTS: tuple[str, ...] = (
    "start_focus",
    "complete_pomodoro",
    "short_break",
    "long_break",
    "pet",
    "idle_tick",
    "night_mode",
    "reset",
)

THEMES: dict[str, dict[str, str]] = {
    "mint": {"bg": "#ecfdf5", "body": "#a7f3d0", "ear": "#6ee7b7", "ink": "#064e3b", "accent": "#10b981"},
    "sakura": {"bg": "#fff1f2", "body": "#fecdd3", "ear": "#fda4af", "ink": "#881337", "accent": "#f43f5e"},
    "sky": {"bg": "#f0f9ff", "body": "#bae6fd", "ear": "#7dd3fc", "ink": "#0c4a6e", "accent": "#0ea5e9"},
    "amber": {"bg": "#fffbeb", "body": "#fde68a", "ear": "#fcd34d", "ink": "#78350f", "accent": "#f59e0b"},
}

QUIPS: dict[str, list[dict[str, str]]] = {
    "idle": [
        {"en": "Ready whenever you are — pick one tiny task!", "zh": "随时待命，先挑一件小事开始吧！"},
        {"en": "I'm guarding your desk and sipping virtual tea.", "zh": "我守着你的桌面，顺便喝口虚拟茶。"},
    ],
    "focus": [
        {"en": "Deep focus mode engaged. You've got this!", "zh": "深度专注模式已开启，稳住你可以的！"},
        {"en": "Shh... notifications can wait until the bell.", "zh": "嘘……消息可以等番茄钟响再看。"},
    ],
    "happy": [
        {"en": "Pomodoro crushed! High-five!", "zh": "番茄钟达成！击个掌！"},
        {"en": "Sparkle energy +10! Great momentum.", "zh": "闪光能量 +10！节奏超棒。"},
    ],
    "sleep": [
        {"en": "Zzz... recharging brain cells for tomorrow.", "zh": "Zzz……正在为明天给大脑充能。"},
        {"en": "Late desk lamps deserve cozy naps.", "zh": "深夜的台灯配一个安心小憩最合适。"},
    ],
    "stretch": [
        {"en": "Roll those shoulders and sip some water!", "zh": "活动一下肩膀，顺便喝口温水吧！"},
        {"en": "Look 20 feet away for 20 seconds — eyes thank you.", "zh": "远眺 20 秒，眼睛会感谢你哦。"},
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "step_mascot",
        "description": "Apply a Pomodoro or interaction event to advance the desk mascot state machine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event": {"type": "string", "enum": list(EVENTS)},
                "state": {"type": "object", "description": "Optional prior mascot state object."},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["event"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_mascot_quip",
        "description": "Return bilingual quip(s) matching a mascot mood.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mood": {"type": "string", "enum": list(MOODS), "default": "idle"},
                "lang": {"type": "string", "enum": ["en", "zh", "both"], "default": "both"},
                "seed": {"type": "integer", "default": 0},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "render_mascot_svg",
        "description": "Render a standalone inline SVG desk mascot avatar reflecting mood, theme, and speech bubble.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mood": {"type": "string", "enum": list(MOODS), "default": "idle"},
                "theme": {"type": "string", "enum": list(THEMES.keys()), "default": "mint"},
                "size": {"type": "integer", "minimum": 96, "maximum": 512, "default": 180},
                "caption": {"type": "string", "description": "Optional speech bubble text."},
            },
            "additionalProperties": False,
        },
    },
]


def _clamp(val: int) -> int:
    return max(0, min(100, int(val)))


def _default_state() -> dict[str, Any]:
    return {
        "mood": "idle",
        "energy": 80,
        "happiness": 75,
        "pomodoros_done": 0,
        "idle_ticks": 0,
        "recommended_break": None,
    }


def get_mascot_quip(mood: str = "idle", lang: str = "both", seed: int = 0) -> dict[str, Any]:
    if mood not in MOODS:
        raise ValueError(f"Unknown mood: {mood!r}")
    if lang not in {"en", "zh", "both"}:
        raise ValueError(f"Unsupported lang: {lang!r}")
    rng = random.Random(int(seed))
    picked = rng.choice(QUIPS[mood])
    if lang == "en":
        return {"mood": mood, "text": picked["en"], "en": picked["en"]}
    if lang == "zh":
        return {"mood": mood, "text": picked["zh"], "zh": picked["zh"]}
    return {"mood": mood, "en": picked["en"], "zh": picked["zh"]}


def step_mascot(
    event: str,
    state: dict[str, Any] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    if event not in EVENTS:
        raise ValueError(f"Unknown event: {event!r}")
    cur = dict(_default_state())
    if state is not None:
        if not isinstance(state, dict):
            raise ValueError("state must be an object")
        cur.update(state)

    mood = str(cur.get("mood", "idle"))
    energy = _clamp(int(cur.get("energy", 80)))
    happiness = _clamp(int(cur.get("happiness", 75)))
    pomodoros = max(0, int(cur.get("pomodoros_done", 0)))
    idle_ticks = max(0, int(cur.get("idle_ticks", 0)))
    recommended_break: str | None = None

    if event == "reset":
        cur = _default_state()
        mood = cur["mood"]
        energy = cur["energy"]
        happiness = cur["happiness"]
        pomodoros = 0
        idle_ticks = 0
    elif event == "start_focus":
        mood = "focus"
        energy = _clamp(energy - 5)
        idle_ticks = 0
    elif event == "complete_pomodoro":
        pomodoros += 1
        mood = "happy"
        happiness = _clamp(happiness + 15)
        energy = _clamp(energy - 12)
        idle_ticks = 0
        recommended_break = "long_break" if pomodoros % 4 == 0 else "short_break"
    elif event == "short_break":
        mood = "stretch"
        energy = _clamp(energy + 12)
        happiness = _clamp(happiness + 5)
        idle_ticks = 0
    elif event == "long_break":
        mood = "stretch"
        energy = _clamp(energy + 28)
        happiness = _clamp(happiness + 10)
        idle_ticks = 0
    elif event == "pet":
        mood = "happy"
        happiness = _clamp(happiness + 12)
        idle_ticks = 0
    elif event == "idle_tick":
        idle_ticks += 1
        if idle_ticks >= 3 or energy <= 20:
            mood = "sleep"
            energy = _clamp(energy + 6)
        else:
            mood = "idle"
            energy = _clamp(energy + 2)
    elif event == "night_mode":
        mood = "sleep"
        energy = _clamp(energy + 20)
        idle_ticks = 0

    new_state = {
        "mood": mood,
        "energy": energy,
        "happiness": happiness,
        "pomodoros_done": pomodoros,
        "idle_ticks": idle_ticks,
        "recommended_break": recommended_break,
    }
    quip = get_mascot_quip(mood=mood, lang="both", seed=int(seed) + pomodoros + idle_ticks)
    return {"event": event, "state": new_state, "quip": quip}


def render_mascot_svg(
    mood: str = "idle",
    theme: str = "mint",
    size: int = 180,
    caption: str = "",
) -> dict[str, Any]:
    if mood not in MOODS:
        raise ValueError(f"Unknown mood: {mood!r}")
    if theme not in THEMES:
        raise ValueError(f"Unknown theme: {theme!r}")
    px = int(size)
    if not (96 <= px <= 512):
        raise ValueError("size must be between 96 and 512")

    pal = THEMES[theme]
    ink = pal["ink"]
    accent = pal["accent"]

    # Mood-specific eyes, mouth, and accessory SVG primitives
    if mood == "happy":
        eyes = (
            f'<path d="M58 92 Q66 80 74 92" stroke="{ink}" stroke-width="5" fill="none" stroke-linecap="round"/>'
            f'<path d="M106 92 Q114 80 122 92" stroke="{ink}" stroke-width="5" fill="none" stroke-linecap="round"/>'
        )
        mouth = f'<path d="M80 108 Q90 120 100 108" stroke="{ink}" stroke-width="4" fill="none" stroke-linecap="round"/>'
        extra = f'<text x="132" y="56" font-size="18" fill="{accent}">✦</text><text x="36" y="60" font-size="14" fill="{accent}">✦</text>'
    elif mood == "focus":
        eyes = (
            f'<rect x="58" y="84" width="16" height="10" rx="3" fill="{ink}"/>'
            f'<rect x="106" y="84" width="16" height="10" rx="3" fill="{ink}"/>'
        )
        mouth = f'<line x1="82" y1="110" x2="98" y2="110" stroke="{ink}" stroke-width="4" stroke-linecap="round"/>'
        extra = (
            f'<rect x="128" y="122" width="22" height="18" rx="4" fill="{accent}"/>'
            f'<text x="139" y="135" font-size="10" text-anchor="middle" fill="#ffffff">25</text>'
        )
    elif mood == "sleep":
        eyes = (
            f'<path d="M58 90 Q66 96 74 90" stroke="{ink}" stroke-width="4" fill="none" stroke-linecap="round"/>'
            f'<path d="M106 90 Q114 96 122 90" stroke="{ink}" stroke-width="4" fill="none" stroke-linecap="round"/>'
        )
        mouth = f'<circle cx="90" cy="111" r="4" fill="{ink}"/>'
        extra = f'<text x="128" y="54" font-size="15" font-weight="bold" fill="{accent}">Zzz</text>'
    elif mood == "stretch":
        eyes = (
            f'<circle cx="66" cy="88" r="6" fill="{ink}"/>'
            f'<circle cx="114" cy="88" r="6" fill="{ink}"/>'
        )
        mouth = f'<path d="M82 108 Q90 114 98 108" stroke="{ink}" stroke-width="4" fill="none" stroke-linecap="round"/>'
        extra = f'<path d="M32 104 Q40 82 50 96" stroke="{ink}" stroke-width="5" fill="none" stroke-linecap="round"/>'
    else:  # idle
        eyes = (
            f'<circle cx="66" cy="88" r="6" fill="{ink}"/>'
            f'<circle cx="114" cy="88" r="6" fill="{ink}"/>'
            f'<circle cx="68" cy="86" r="2" fill="#ffffff"/>'
            f'<circle cx="116" cy="86" r="2" fill="#ffffff"/>'
        )
        mouth = f'<path d="M84 109 Q90 115 96 109" stroke="{ink}" stroke-width="3.5" fill="none" stroke-linecap="round"/>'
        extra = ""

    bubble = ""
    if caption.strip():
        safe_text = html.escape(caption.strip()[:36])
        bubble = (
            f'<rect x="18" y="146" width="144" height="24" rx="10" fill="#ffffff" stroke="{accent}" stroke-width="2"/>'
            f'<text x="90" y="162" font-family="sans-serif" font-size="11" text-anchor="middle" fill="{ink}">{safe_text}</text>'
        )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" width="{px}" height="{px}" role="img" aria-label="desk mascot {mood}">'
        f'<rect width="180" height="180" rx="28" fill="{pal["bg"]}"/>'
        f'<polygon points="48,72 58,34 80,62" fill="{pal["ear"]}" stroke="{ink}" stroke-width="4" stroke-linejoin="round"/>'
        f'<polygon points="132,72 122,34 100,62" fill="{pal["ear"]}" stroke="{ink}" stroke-width="4" stroke-linejoin="round"/>'
        f'<ellipse cx="90" cy="100" rx="50" ry="42" fill="{pal["body"]}" stroke="{ink}" stroke-width="4"/>'
        f'<ellipse cx="52" cy="104" rx="8" ry="5" fill="{accent}" opacity="0.35"/>'
        f'<ellipse cx="128" cy="104" rx="8" ry="5" fill="{accent}" opacity="0.35"/>'
        f"{eyes}{mouth}{extra}{bubble}"
        "</svg>"
    )
    return {"mood": mood, "theme": theme, "size": px, "svg": svg}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "step_mascot":
            return {"ok": True, "result": step_mascot(**args)}
        if tool_name == "get_mascot_quip":
            return {"ok": True, "result": get_mascot_quip(**args)}
        if tool_name == "render_mascot_svg":
            return {"ok": True, "result": render_mascot_svg(**args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Desk Mascot Widget CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid --args JSON: {exc}"}))
        return 2
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
