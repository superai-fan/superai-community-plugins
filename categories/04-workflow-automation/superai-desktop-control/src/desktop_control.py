#!/usr/bin/env python3
"""SuperAI Desktop Control — Clean-room declarative GUI automation planner, DPI mapper & safety guard."""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-desktop-control"

ALLOWED_ACTIONS = frozenset({"click", "double_click", "right_click", "move", "type_text", "hotkey", "scroll", "wait"})
HIGH_RISK_HOTKEYS = frozenset({"alt+f4", "ctrl+alt+del", "cmd+q", "win+r", "ctrl+shift+del"})
SENSITIVE_WINDOW_RE = re.compile(r"(?i)(?:password|keychain|wallet|bank|payment|credential|1password|bitwarden)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_screen_coordinates",
        "description": "Normalize relative (0..1) or logical coordinates to physical display pixels with DPI scaling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number"},
                "y": {"type": "number"},
                "screen_width": {"type": "integer"},
                "screen_height": {"type": "integer"},
                "dpi_scale": {"type": "number"},
                "normalized": {"type": "boolean"},
            },
            "required": ["x", "y", "screen_width", "screen_height"],
        },
    },
    {
        "name": "compile_gui_macro",
        "description": "Validate and compile a declarative desktop automation workflow with per-step risk annotations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array"},
                "target_window": {"type": "string"},
                "screen_width": {"type": "integer"},
                "screen_height": {"type": "integer"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "simulate_gui_plan",
        "description": "Dry-run a compiled GUI action plan and output a deterministic audit trace without touching OS input.",
        "inputSchema": {
            "type": "object",
            "properties": {"steps": {"type": "array"}, "target_window": {"type": "string"}},
            "required": ["steps"],
        },
    },
]


def map_screen_coordinates(
    x: float,
    y: float,
    screen_width: int = 1920,
    screen_height: int = 1080,
    dpi_scale: float = 1.0,
    normalized: bool = False,
) -> dict[str, Any]:
    w = max(1, int(screen_width))
    h = max(1, int(screen_height))
    scale = max(0.5, min(4.0, float(dpi_scale)))
    if normalized:
        lx = max(0.0, min(1.0, float(x))) * w
        ly = max(0.0, min(1.0, float(y))) * h
    else:
        lx = max(0.0, min(float(w - 1), float(x)))
        ly = max(0.0, min(float(h - 1), float(y)))
    return {
        "ok": True,
        "logical_x": round(lx),
        "logical_y": round(ly),
        "physical_x": round(lx * scale),
        "physical_y": round(ly * scale),
        "dpi_scale": scale,
        "in_bounds": (0 <= round(lx) < w and 0 <= round(ly) < h),
    }


def compile_gui_macro(
    steps: list[dict[str, Any]],
    target_window: str = "Workspace",
    screen_width: int = 1920,
    screen_height: int = 1080,
) -> dict[str, Any]:
    if not isinstance(steps, list) or not steps:
        return {"ok": False, "error": "steps must be a non-empty list"}
    window_sensitive = bool(SENSITIVE_WINDOW_RE.search(target_window or ""))
    compiled: list[dict[str, Any]] = []
    requires_confirmation = window_sensitive
    for idx, step in enumerate(steps, 1):
        action = str(step.get("action", "")).strip().lower()
        if action not in ALLOWED_ACTIONS:
            return {"ok": False, "error": f"Step {idx}: unsupported action {action!r}"}
        item: dict[str, Any] = {"step": idx, "action": action, "risk": "low"}
        if action in {"click", "double_click", "right_click", "move"}:
            coords = map_screen_coordinates(
                float(step.get("x", 0)),
                float(step.get("y", 0)),
                screen_width=screen_width,
                screen_height=screen_height,
                normalized=bool(step.get("normalized", False)),
            )
            item.update({"x": coords["logical_x"], "y": coords["logical_y"]})
        elif action == "hotkey":
            combo = "+".join(str(k).strip().lower() for k in step.get("keys", []))
            item["combo"] = combo
            if combo in HIGH_RISK_HOTKEYS:
                item["risk"] = "high"
                requires_confirmation = True
        elif action == "type_text":
            txt = str(step.get("text", ""))
            item["char_count"] = len(txt)
            if window_sensitive:
                item["risk"] = "high"
        elif action == "wait":
            item["ms"] = max(0, min(30000, int(step.get("ms", 250))))
        elif action == "scroll":
            item["delta_y"] = int(step.get("delta_y", -120))
        compiled.append(item)
    return {
        "ok": True,
        "target_window": target_window,
        "window_sensitive": window_sensitive,
        "requires_confirmation": requires_confirmation,
        "step_count": len(compiled),
        "compiled_steps": compiled,
    }


def simulate_gui_plan(steps: list[dict[str, Any]], target_window: str = "Workspace") -> dict[str, Any]:
    plan = compile_gui_macro(steps, target_window=target_window)
    if not plan["ok"]:
        return plan
    trace = [
        {"step": s["step"], "action": s["action"], "status": "DRY_RUN_OK", "risk": s["risk"]}
        for s in plan["compiled_steps"]
    ]
    return {
        "ok": True,
        "mode": "dry_run",
        "target_window": target_window,
        "requires_confirmation": plan["requires_confirmation"],
        "trace": trace,
    }


def handle_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    dispatch = {
        "map_screen_coordinates": map_screen_coordinates,
        "compile_gui_macro": compile_gui_macro,
        "simulate_gui_plan": simulate_gui_plan,
    }
    fn = dispatch.get(name)
    if fn is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Desktop Control Clean-Room CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str, default=None)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        if not isinstance(payload, dict):
            print(json.dumps({"ok": False, "error": "Arguments must be a JSON object"}))
            return 2
        res = handle_tool(ns.tool, payload)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
