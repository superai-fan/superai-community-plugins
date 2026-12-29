"""Interactive Shortcut Cheat-Sheet HTML Gen (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ui-kbd-cheatsheet"

KEY_ALIASES = {
    "control": "ctrl",
    "ctl": "ctrl",
    "command": "cmd",
    "meta": "cmd",
    "option": "alt",
    "opt": "alt",
    "return": "enter",
    "escape": "esc",
    "delete": "del",
    "backspace": "bksp",
    "spacebar": "space",
    "arrowup": "up",
    "arrowdown": "down",
    "arrowleft": "left",
    "arrowright": "right",
}

MAC_GLYPHS = {
    "mod": "⌘",
    "cmd": "⌘",
    "ctrl": "⌃",
    "alt": "⌥",
    "shift": "⇧",
    "enter": "↩",
    "esc": "Esc",
    "tab": "⇥",
    "bksp": "⌫",
    "del": "⌦",
    "space": "Space",
    "up": "↑",
    "down": "↓",
    "left": "←",
    "right": "→",
}

PC_LABELS = {
    "mod": "Ctrl",
    "cmd": "Win",
    "ctrl": "Ctrl",
    "alt": "Alt",
    "shift": "Shift",
    "enter": "Enter",
    "esc": "Esc",
    "tab": "Tab",
    "bksp": "Backspace",
    "del": "Del",
    "space": "Space",
    "up": "↑",
    "down": "↓",
    "left": "←",
    "right": "→",
}

MODIFIER_ORDER = {"mod": 0, "cmd": 1, "ctrl": 2, "alt": 3, "shift": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "format_keycap_combo",
        "description": (
            "Normalize a shortcut chord (e.g. 'Mod+Shift+P') into macOS, Windows, or "
            "Linux display glyphs and semantic HTML <kbd> markup."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "combo": {"type": "string", "description": "Shortcut string separated by '+'."},
                "os": {
                    "type": "string",
                    "enum": ["mac", "win", "linux"],
                    "description": "Target OS style (default mac).",
                },
            },
            "required": ["combo"],
        },
    },
    {
        "name": "detect_shortcut_duplicates",
        "description": (
            "Scan categorized shortcut definitions for duplicate normalized key chords "
            "within the same scope."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {
                    "type": "array",
                    "description": "List of category groups containing shortcut items.",
                    "items": {"type": "object"},
                },
            },
            "required": ["groups"],
        },
    },
    {
        "name": "render_cheatsheet_html",
        "description": (
            "Compile categorized keyboard shortcuts into a crisp, zero-CDN, printable "
            "HTML cheat sheet with cross-OS <kbd> keycaps and light/dark themes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Cheat sheet title."},
                "groups": {
                    "type": "array",
                    "description": "Shortcut category groups.",
                    "items": {"type": "object"},
                },
                "os": {
                    "type": "string",
                    "enum": ["mac", "win", "linux", "both"],
                    "description": "Display OS format (default both).",
                },
                "theme": {
                    "type": "string",
                    "enum": ["light", "dark"],
                    "description": "Color theme preset (default light).",
                },
                "include_document": {
                    "type": "boolean",
                    "description": "Wrap output in a full standalone HTML document.",
                },
            },
            "required": ["groups"],
        },
    },
    {
        "name": "export_cheatsheet_markdown",
        "description": (
            "Export categorized keyboard shortcuts as a clean Markdown reference table "
            "showing macOS and Windows/Linux key chords."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Markdown heading title."},
                "groups": {
                    "type": "array",
                    "description": "Shortcut category groups.",
                    "items": {"type": "object"},
                },
            },
            "required": ["groups"],
        },
    },
]


def _normalize_tokens(combo: str) -> list[str]:
    if not isinstance(combo, str) or not combo.strip():
        raise ValueError("combo must be a non-empty string.")
    parts = [p.strip() for p in combo.split("+") if p.strip()]
    norm: list[str] = []
    for p in parts:
        low = p.lower()
        canonical = KEY_ALIASES.get(low, low)
        if canonical not in norm:
            norm.append(canonical)
    mods = sorted([t for t in norm if t in MODIFIER_ORDER], key=lambda k: MODIFIER_ORDER[k])
    keys = [t for t in norm if t not in MODIFIER_ORDER]
    return mods + keys


def format_keycap_combo(combo: str, os_name: str = "mac") -> dict[str, Any]:
    """Normalize a shortcut combo into platform glyphs and <kbd> HTML."""
    os_low = str(os_name or "mac").strip().lower()
    if os_low not in {"mac", "win", "linux"}:
        raise ValueError("os must be 'mac', 'win', or 'linux'.")
    tokens = _normalize_tokens(combo)
    table = MAC_GLYPHS if os_low == "mac" else PC_LABELS
    labels = [table[t] if t in table else t.upper() for t in tokens]
    sep = "" if os_low == "mac" else "+"
    if os_low == "linux":
        labels = ["Super" if t == "cmd" else lbl for t, lbl in zip(tokens, labels)]
    kbd_html = "".join(f"<kbd class=\"kc\">{html.escape(lbl)}</kbd>" for lbl in labels)
    if os_low != "mac":
        kbd_html = '<span class="kplus">+</span>'.join(
            f"<kbd class=\"kc\">{html.escape(lbl)}</kbd>" for lbl in labels
        )
    return {
        "plugin_id": PLUGIN_ID,
        "os": os_low,
        "canonical": "+".join(tokens),
        "tokens": labels,
        "display": sep.join(labels),
        "html": f'<span class="kchord">{kbd_html}</span>',
    }


def detect_shortcut_duplicates(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Find exact duplicate normalized shortcut chords per scope."""
    if not isinstance(groups, list):
        raise ValueError("groups must be a list.")
    seen: dict[tuple[str, str], list[str]] = {}
    total = 0
    for g_idx, grp in enumerate(groups):
        if not isinstance(grp, dict):
            raise ValueError(f"groups[{g_idx}] must be an object.")
        cat = str(grp.get("category") or f"Group {g_idx + 1}")
        for item in grp.get("items", []):
            if not isinstance(item, dict):
                continue
            keys = str(item.get("keys") or "")
            if not keys.strip():
                continue
            total += 1
            canon = "+".join(_normalize_tokens(keys))
            scope = str(item.get("scope") or "global").strip().lower()
            action = f"{cat}: {item.get('action', 'Unnamed')}"
            seen.setdefault((scope, canon), []).append(action)

    duplicates = [
        {"scope": scope, "canonical": canon, "actions": actions}
        for (scope, canon), actions in seen.items()
        if len(actions) > 1
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "total_shortcuts": total,
        "duplicate_count": len(duplicates),
        "duplicates": duplicates,
        "clean": len(duplicates) == 0,
    }


def render_cheatsheet_html(
    groups: list[dict[str, Any]],
    title: str = "Keyboard Shortcuts",
    os_mode: str = "both",
    theme: str = "light",
    include_document: bool = False,
) -> dict[str, Any]:
    """Render a zero-CDN printable HTML shortcut cheat sheet."""
    if not isinstance(groups, list) or not groups:
        raise ValueError("groups must be a non-empty list.")
    if os_mode not in {"mac", "win", "linux", "both"}:
        raise ValueError("os must be 'mac', 'win', 'linux', or 'both'.")
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")

    is_dark = theme == "dark"
    bg = "#0f172a" if is_dark else "#f8fafc"
    card = "#1e293b" if is_dark else "#ffffff"
    fg = "#f8fafc" if is_dark else "#0f172a"
    muted = "#94a3b8" if is_dark else "#475569"
    border = "#334155" if is_dark else "#cbd5e1"
    key_bg = "#334155" if is_dark else "#f1f5f9"

    css = (
        f".ks-sheet{{background:{bg};color:{fg};padding:20px;font-family:system-ui,sans-serif;border-radius:12px;}}"
        f".ks-title{{margin:0 0 14px;font-size:20px;font-weight:700;}}"
        f".ks-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:14px;}}"
        f".ks-card{{background:{card};border:1px solid {border};border-radius:10px;padding:12px;break-inside:avoid;}}"
        f".ks-card h2{{margin:0 0 8px;font-size:13px;text-transform:uppercase;letter-spacing:0.04em;color:{muted};}}"
        f".ks-row{{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:5px 0;border-bottom:1px solid {border};font-size:13px;}}"
        f".ks-row:last-child{{border-bottom:0;}}"
        f".kc{{display:inline-block;padding:2px 6px;border-radius:5px;background:{key_bg};border:1px solid {border};font-family:ui-monospace,monospace;font-size:11px;font-weight:600;}}"
        f".kplus{{margin:0 2px;color:{muted};font-size:11px;}}"
        f".ks-keys{{display:flex;flex-direction:column;align-items:flex-end;gap:2px;}}"
        "@media print{.ks-sheet{background:#fff;color:#000;padding:0;}.ks-card{border-color:#999;}}"
    )

    sections: list[str] = []
    total_items = 0
    for g_idx, grp in enumerate(groups):
        if not isinstance(grp, dict):
            raise ValueError(f"groups[{g_idx}] must be an object.")
        cat = html.escape(str(grp.get("category") or f"Group {g_idx + 1}"))
        rows_html: list[str] = []
        for item in grp.get("items", []):
            if not isinstance(item, dict):
                continue
            keys = str(item.get("keys") or "").strip()
            action = html.escape(str(item.get("action") or ""))
            if not keys:
                continue
            total_items += 1
            if os_mode == "both":
                mac_h = format_keycap_combo(keys, "mac")["html"]
                win_h = format_keycap_combo(keys, "win")["html"]
                key_cell = f'<span class="ks-keys">{mac_h}{win_h}</span>'
            else:
                key_cell = f'<span class="ks-keys">{format_keycap_combo(keys, os_mode)["html"]}</span>'
            rows_html.append(f'<div class="ks-row"><span>{action}</span>{key_cell}</div>')
        sections.append(f'<section class="ks-card"><h2>{cat}</h2>{"".join(rows_html)}</section>')

    dup_info = detect_shortcut_duplicates(groups)
    body = (
        f'<style>{css}</style>'
        f'<div class="ks-sheet" role="region" aria-label="{html.escape(title)}">'
        f'<h1 class="ks-title">{html.escape(title)}</h1>'
        f'<div class="ks-grid">{"".join(sections)}</div>'
        f'</div>'
    )
    if include_document:
        body = (
            '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title></head>'
            f'<body style="margin:16px;background:{bg};">{body}</body></html>'
        )
    return {
        "plugin_id": PLUGIN_ID,
        "group_count": len(groups),
        "shortcut_count": total_items,
        "duplicate_count": dup_info["duplicate_count"],
        "html": body,
    }


def export_cheatsheet_markdown(
    groups: list[dict[str, Any]],
    title: str = "Keyboard Shortcuts",
) -> dict[str, Any]:
    """Export categorized shortcuts as a cross-OS Markdown table."""
    if not isinstance(groups, list) or not groups:
        raise ValueError("groups must be a non-empty list.")
    lines = [f"# {title}", ""]
    count = 0
    for g_idx, grp in enumerate(groups):
        if not isinstance(grp, dict):
            raise ValueError(f"groups[{g_idx}] must be an object.")
        cat = str(grp.get("category") or f"Group {g_idx + 1}")
        lines.extend([f"## {cat}", "", "| Action | macOS | Windows / Linux |", "| :--- | :--- | :--- |"])
        for item in grp.get("items", []):
            if not isinstance(item, dict) or not str(item.get("keys") or "").strip():
                continue
            keys = str(item["keys"])
            action = str(item.get("action") or "").replace("|", "\\|")
            mac_d = format_keycap_combo(keys, "mac")["display"]
            win_d = format_keycap_combo(keys, "win")["display"]
            lines.append(f"| {action} | `{mac_d}` | `{win_d}` |")
            count += 1
        lines.append("")
    return {
        "plugin_id": PLUGIN_ID,
        "shortcut_count": count,
        "markdown": "\n".join(lines).strip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "format_keycap_combo":
        return format_keycap_combo(args.get("combo", ""), os_name=str(args.get("os", "mac")))
    if name == "detect_shortcut_duplicates":
        return detect_shortcut_duplicates(args.get("groups", []))
    if name == "render_cheatsheet_html":
        return render_cheatsheet_html(
            groups=args.get("groups", []),
            title=str(args.get("title", "Keyboard Shortcuts")),
            os_mode=str(args.get("os", "both")),
            theme=str(args.get("theme", "light")),
            include_document=bool(args.get("include_document", False)),
        )
    if name == "export_cheatsheet_markdown":
        return export_cheatsheet_markdown(
            groups=args.get("groups", []),
            title=str(args.get("title", "Keyboard Shortcuts")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Interactive Shortcut Cheat-Sheet HTML Gen CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
