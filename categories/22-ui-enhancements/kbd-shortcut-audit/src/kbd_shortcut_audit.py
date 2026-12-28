"""Pure-stdlib keyboard shortcut normalizer, conflict auditor, translator, and cheat-sheet exporter."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-kbd-shortcut-audit"

_MOD_ORDER = ("Ctrl", "Alt", "Shift", "Meta", "Mod")

_MOD_ALIASES: dict[str, str] = {
    "ctrl": "Ctrl",
    "control": "Ctrl",
    "ctl": "Ctrl",
    "⌃": "Ctrl",
    "alt": "Alt",
    "opt": "Alt",
    "option": "Alt",
    "⌥": "Alt",
    "shift": "Shift",
    "shft": "Shift",
    "⇧": "Shift",
    "cmd": "Meta",
    "command": "Meta",
    "meta": "Meta",
    "super": "Meta",
    "win": "Meta",
    "windows": "Meta",
    "⌘": "Meta",
    "mod": "Mod",
    "cmdorctrl": "Mod",
    "ctrlcmd": "Mod",
    "primary": "Mod",
}

_KEY_ALIASES: dict[str, str] = {
    "esc": "Escape",
    "escape": "Escape",
    "enter": "Enter",
    "return": "Enter",
    "ret": "Enter",
    "tab": "Tab",
    "space": "Space",
    "spacebar": "Space",
    "bksp": "Backspace",
    "backspace": "Backspace",
    "del": "Delete",
    "delete": "Delete",
    "ins": "Insert",
    "insert": "Insert",
    "up": "ArrowUp",
    "arrowup": "ArrowUp",
    "down": "ArrowDown",
    "arrowdown": "ArrowDown",
    "left": "ArrowLeft",
    "arrowleft": "ArrowLeft",
    "right": "ArrowRight",
    "arrowright": "ArrowRight",
    "pgup": "PageUp",
    "pageup": "PageUp",
    "pgdn": "PageDown",
    "pagedown": "PageDown",
    "home": "Home",
    "end": "End",
    "plus": "+",
    "minus": "-",
    "comma": ",",
    "period": ".",
    "slash": "/",
    "backslash": "\\",
}

_MAC_SYMBOLS = {
    "Ctrl": "⌃",
    "Alt": "⌥",
    "Shift": "⇧",
    "Meta": "⌘",
}

_OS_RESERVED: dict[str, dict[str, str]] = {
    "mac": {
        "Meta+Q": "Quit application",
        "Meta+H": "Hide application",
        "Meta+M": "Minimize window",
        "Meta+Tab": "Switch application",
        "Meta+Space": "Spotlight search",
        "Alt+Meta+Escape": "Force Quit dialog",
        "Ctrl+Meta+Q": "Lock screen",
    },
    "win": {
        "Alt+F4": "Close active window",
        "Alt+Tab": "Switch active window",
        "Ctrl+Alt+Delete": "Windows security screen",
        "Ctrl+Shift+Escape": "Open Task Manager",
        "Meta+L": "Lock workstation",
        "Meta+D": "Show desktop",
        "Meta+E": "Open File Explorer",
    },
    "linux": {
        "Alt+F4": "Close active window",
        "Alt+Tab": "Switch active window",
        "Ctrl+Alt+Delete": "System session action",
        "Meta+L": "Lock screen",
    },
}

_BROWSER_RESERVED: dict[str, str] = {
    "Mod+T": "Open new browser tab",
    "Mod+W": "Close current browser tab",
    "Mod+N": "Open new browser window",
    "Mod+Shift+T": "Reopen closed tab",
    "Mod+L": "Focus address bar",
    "Mod+R": "Reload page",
    "Mod+Tab": "Switch to next tab",
    "F5": "Reload page",
    "F11": "Toggle fullscreen",
    "F12": "Open developer tools",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_keybinding",
        "description": "Normalize a single shortcut or multi-step chord across OS modifier conventions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "binding": {"type": "string", "description": "Shortcut string, e.g. 'CmdOrCtrl+Shift+P' or 'Ctrl+K Ctrl+S'."},
                "target_os": {"type": "string", "enum": ["portable", "mac", "win", "linux"], "default": "portable"},
            },
            "required": ["binding"],
        },
    },
    {
        "name": "audit_shortcut_conflicts",
        "description": "Detect exact, prefix, OS-reserved, and browser-reserved conflicts across bindings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bindings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "command": {"type": "string"},
                            "key": {"type": "string"},
                            "context": {"type": "string", "default": "global"},
                        },
                        "required": ["command", "key"],
                    },
                },
                "target_os": {"type": "string", "enum": ["mac", "win", "linux"], "default": "win"},
                "check_browser": {"type": "boolean", "default": True},
            },
            "required": ["bindings"],
        },
    },
    {
        "name": "translate_keybindings",
        "description": "Translate keybindings between macOS and Windows/Linux conventions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bindings": {"type": "array", "items": {"type": "object"}},
                "source_os": {"type": "string", "enum": ["mac", "win", "linux", "portable"], "default": "mac"},
                "target_os": {"type": "string", "enum": ["mac", "win", "linux", "portable"], "default": "win"},
            },
            "required": ["bindings"],
        },
    },
    {
        "name": "export_cheatsheet",
        "description": "Export categorized keyboard shortcut cheat sheet as Markdown or zero-CDN HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bindings": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Keyboard Shortcuts"},
                "format": {"type": "string", "enum": ["markdown", "html"], "default": "markdown"},
                "target_os": {"type": "string", "enum": ["mac", "win", "linux", "portable"], "default": "win"},
            },
            "required": ["bindings"],
        },
    },
]


def _resolve_mod(mod: str, target_os: str) -> str:
    if mod == "Mod":
        if target_os == "mac":
            return "Meta"
        if target_os in {"win", "linux"}:
            return "Ctrl"
        return "Mod"
    return mod


def _parse_single_step(step: str) -> tuple[list[str], str]:
    raw = step.strip()
    if not raw:
        raise ValueError("Empty chord step")

    # Handle compact macOS symbol sequences like "⌘⌥I"
    symbol_mods: list[str] = []
    if any(sym in raw for sym in ("⌃", "⌥", "⇧", "⌘")) and "+" not in raw:
        idx = 0
        while idx < len(raw) and raw[idx] in _MOD_ALIASES:
            symbol_mods.append(_MOD_ALIASES[raw[idx]])
            idx += 1
        rest = raw[idx:].strip()
        if not rest:
            raise ValueError(f"Chord step '{step}' is missing a primary key")
        raw_parts = symbol_mods + [rest]
    else:
        raw_parts = []
        # Support literal trailing '+' such as "Ctrl++"
        if raw.endswith("++"):
            prefix = raw[:-2]
            raw_parts = [p.strip() for p in prefix.split("+") if p.strip()] + ["+"]
        elif raw == "+":
            raw_parts = ["+"]
        else:
            raw_parts = [p.strip() for p in raw.split("+") if p.strip()]

    if not raw_parts:
        raise ValueError(f"Invalid chord step '{step}'")

    mods: set[str] = set()
    keys: list[str] = []
    for part in raw_parts:
        lower = part.lower()
        if part in _MOD_ALIASES:
            mods.add(_MOD_ALIASES[part])
        elif lower in _MOD_ALIASES and len(raw_parts) > 1:
            mods.add(_MOD_ALIASES[lower])
        else:
            if lower in _KEY_ALIASES:
                keys.append(_KEY_ALIASES[lower])
            elif re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", lower):
                keys.append(lower.upper())
            elif len(part) == 1:
                keys.append(part.upper() if part.isalpha() else part)
            else:
                keys.append(part[:1].upper() + part[1:])

    if len(keys) != 1:
        raise ValueError(f"Chord step '{step}' must contain exactly one primary key, found {keys}")
    ordered_mods = [m for m in _MOD_ORDER if m in mods]
    return ordered_mods, keys[0]


def _format_step(mods: list[str], key: str, target_os: str, mac_symbols: bool = False) -> str:
    resolved = {_resolve_mod(m, target_os) for m in mods}
    ordered = [m for m in _MOD_ORDER if m in resolved]
    if target_os == "mac" and mac_symbols:
        mod_text = "".join(_MAC_SYMBOLS.get(m, m) for m in ordered)
        return f"{mod_text}{key}"
    return "+".join(ordered + [key])


def normalize_keybinding(binding: str, target_os: str = "portable") -> dict[str, Any]:
    """Normalize a shortcut or chord into canonical portable, macOS, and Win/Linux forms."""
    if not isinstance(binding, str) or not binding.strip():
        raise ValueError("binding must be a non-empty string")
    if target_os not in {"portable", "mac", "win", "linux"}:
        raise ValueError(f"Unsupported target_os: {target_os}")

    steps_raw = [tok for tok in binding.strip().split() if tok]
    parsed_steps = [_parse_single_step(tok) for tok in steps_raw]

    canonical_steps = [_format_step(m, k, target_os) for m, k in parsed_steps]
    portable_steps = [_format_step(m, k, "portable") for m, k in parsed_steps]
    mac_steps = [_format_step(m, k, "mac") for m, k in parsed_steps]
    mac_sym_steps = [_format_step(m, k, "mac", mac_symbols=True) for m, k in parsed_steps]
    win_steps = [_format_step(m, k, "win") for m, k in parsed_steps]

    return {
        "input": binding,
        "target_os": target_os,
        "canonical": " ".join(canonical_steps),
        "portable": " ".join(portable_steps),
        "mac": " ".join(mac_steps),
        "mac_symbols": " ".join(mac_sym_steps),
        "win_linux": " ".join(win_steps),
        "is_chord": len(parsed_steps) > 1,
        "steps": [{"modifiers": m, "key": k} for m, k in parsed_steps],
    }


def _contexts_overlap(ctx_a: str, ctx_b: str) -> bool:
    a = (ctx_a or "global").strip().lower()
    b = (ctx_b or "global").strip().lower()
    return a == "global" or b == "global" or a == b


def audit_shortcut_conflicts(
    bindings: list[dict[str, Any]],
    target_os: str = "win",
    check_browser: bool = True,
) -> dict[str, Any]:
    """Detect exact, prefix, OS-reserved, and browser-reserved conflicts."""
    if not isinstance(bindings, list):
        raise ValueError("bindings must be a list")
    if target_os not in {"mac", "win", "linux"}:
        raise ValueError(f"Unsupported target_os: {target_os}")

    normalized: list[dict[str, Any]] = []
    invalid_entries: list[dict[str, Any]] = []
    for idx, entry in enumerate(bindings):
        if not isinstance(entry, dict) or "command" not in entry or "key" not in entry:
            invalid_entries.append({"index": idx, "reason": "Missing command or key"})
            continue
        try:
            norm = normalize_keybinding(str(entry["key"]), target_os=target_os)
        except ValueError as exc:
            invalid_entries.append({"index": idx, "command": entry.get("command"), "reason": str(exc)})
            continue
        normalized.append(
            {
                "command": str(entry["command"]),
                "context": str(entry.get("context", "global")),
                "canonical": norm["canonical"],
                "portable": norm["portable"],
                "steps": norm["canonical"].split(" "),
                "raw": entry["key"],
            }
        )

    conflicts: list[dict[str, Any]] = []
    os_map = _OS_RESERVED.get(target_os, {})
    browser_map_resolved: dict[str, str] = {}
    if check_browser:
        for bkey, reason in _BROWSER_RESERVED.items():
            resolved = normalize_keybinding(bkey, target_os=target_os)["canonical"]
            browser_map_resolved[resolved] = reason

    for i in range(len(normalized)):
        a = normalized[i]
        # OS reserved check
        if a["canonical"] in os_map:
            conflicts.append(
                {
                    "type": "os_reserved",
                    "severity": "error",
                    "key": a["canonical"],
                    "commands": [a["command"]],
                    "context": a["context"],
                    "reason": f"Conflicts with {target_os} reserved shortcut: {os_map[a['canonical']]}",
                }
            )
        # Browser reserved check
        if check_browser and a["canonical"] in browser_map_resolved:
            conflicts.append(
                {
                    "type": "browser_reserved",
                    "severity": "warning",
                    "key": a["canonical"],
                    "commands": [a["command"]],
                    "context": a["context"],
                    "reason": f"Conflicts with browser shortcut: {browser_map_resolved[a['canonical']]}",
                }
            )
        for j in range(i + 1, len(normalized)):
            b = normalized[j]
            if not _contexts_overlap(a["context"], b["context"]):
                continue
            if a["canonical"] == b["canonical"]:
                conflicts.append(
                    {
                        "type": "exact",
                        "severity": "error",
                        "key": a["canonical"],
                        "commands": [a["command"], b["command"]],
                        "contexts": [a["context"], b["context"]],
                        "reason": "Identical keybinding assigned to multiple commands in overlapping contexts.",
                    }
                )
            elif len(a["steps"]) < len(b["steps"]) and b["steps"][: len(a["steps"])] == a["steps"]:
                conflicts.append(
                    {
                        "type": "prefix",
                        "severity": "error",
                        "key": a["canonical"],
                        "shadowed_key": b["canonical"],
                        "commands": [a["command"], b["command"]],
                        "contexts": [a["context"], b["context"]],
                        "reason": f"'{a['canonical']}' shadows chord '{b['canonical']}'.",
                    }
                )
            elif len(b["steps"]) < len(a["steps"]) and a["steps"][: len(b["steps"])] == b["steps"]:
                conflicts.append(
                    {
                        "type": "prefix",
                        "severity": "error",
                        "key": b["canonical"],
                        "shadowed_key": a["canonical"],
                        "commands": [b["command"], a["command"]],
                        "contexts": [b["context"], a["context"]],
                        "reason": f"'{b['canonical']}' shadows chord '{a['canonical']}'.",
                    }
                )

    counts = {"exact": 0, "prefix": 0, "os_reserved": 0, "browser_reserved": 0}
    penalty = 0
    for c in conflicts:
        counts[c["type"]] += 1
        penalty += 20 if c["severity"] == "error" else 8
    score = max(0, 100 - penalty - len(invalid_entries) * 10)
    return {
        "target_os": target_os,
        "checked_count": len(normalized),
        "invalid_entries": invalid_entries,
        "conflict_count": len(conflicts),
        "summary": counts,
        "score": score,
        "clean": len(conflicts) == 0 and len(invalid_entries) == 0,
        "conflicts": conflicts,
    }


def translate_keybindings(
    bindings: list[dict[str, Any]],
    source_os: str = "mac",
    target_os: str = "win",
) -> dict[str, Any]:
    """Translate keybindings between macOS, Windows/Linux, and portable conventions."""
    if not isinstance(bindings, list):
        raise ValueError("bindings must be a list")
    if source_os not in {"mac", "win", "linux", "portable"} or target_os not in {"mac", "win", "linux", "portable"}:
        raise ValueError("Invalid source_os or target_os")

    translated: list[dict[str, Any]] = []
    for entry in bindings:
        if not isinstance(entry, dict) or "key" not in entry:
            raise ValueError("Each binding entry must be an object with a 'key' field")
        norm = normalize_keybinding(str(entry["key"]), target_os="portable")
        out_steps: list[str] = []
        for step in norm["steps"]:
            mods: list[str] = []
            for mod in step["modifiers"]:
                if source_os == "mac" and target_os in {"win", "linux"}:
                    if mod == "Meta":
                        mods.append("Ctrl")
                    elif mod == "Ctrl":
                        mods.append("Ctrl")
                    elif mod == "Mod":
                        mods.append("Ctrl")
                    else:
                        mods.append(mod)
                elif source_os in {"win", "linux"} and target_os == "mac":
                    if mod in {"Ctrl", "Mod"}:
                        mods.append("Meta")
                    else:
                        mods.append(mod)
                elif target_os == "portable":
                    if (source_os == "mac" and mod == "Meta") or (source_os in {"win", "linux"} and mod == "Ctrl"):
                        mods.append("Mod")
                    else:
                        mods.append(mod)
                else:
                    mods.append(_resolve_mod(mod, target_os))
            out_steps.append(_format_step(mods, step["key"], target_os))
        item = dict(entry)
        item["source_key"] = entry["key"]
        item["translated_key"] = " ".join(out_steps)
        item["source_os"] = source_os
        item["target_os"] = target_os
        translated.append(item)

    return {
        "source_os": source_os,
        "target_os": target_os,
        "count": len(translated),
        "bindings": translated,
    }


def export_cheatsheet(
    bindings: list[dict[str, Any]],
    title: str = "Keyboard Shortcuts",
    fmt: str = "markdown",
    target_os: str = "win",
) -> dict[str, Any]:
    """Export categorized keyboard shortcut cheat sheet in Markdown or zero-CDN HTML."""
    if not isinstance(bindings, list):
        raise ValueError("bindings must be a list")
    if fmt not in {"markdown", "html"}:
        raise ValueError(f"Unsupported format: {fmt}")

    groups: dict[str, list[dict[str, str]]] = {}
    for entry in bindings:
        if not isinstance(entry, dict) or "command" not in entry or "key" not in entry:
            continue
        category = str(entry.get("category") or "General")
        norm = normalize_keybinding(str(entry["key"]), target_os=target_os)
        groups.setdefault(category, []).append(
            {
                "command": str(entry["command"]),
                "description": str(entry.get("description") or entry["command"]),
                "context": str(entry.get("context") or "global"),
                "key": norm["mac_symbols"] if target_os == "mac" else norm["canonical"],
                "alt_key": norm["win_linux"] if target_os == "mac" else norm["mac_symbols"],
            }
        )

    if fmt == "markdown":
        lines = [f"# {title}", ""]
        for category, rows in sorted(groups.items()):
            lines.append(f"## {category}")
            lines.append("")
            lines.append("| Action | Shortcut | Context |")
            lines.append("| --- | --- | --- |")
            for row in rows:
                lines.append(f"| {row['description']} | `{row['key']}` | {row['context']} |")
            lines.append("")
        return {"format": "markdown", "title": title, "categories": len(groups), "content": "\n".join(lines).strip()}

    sections: list[str] = []
    for category, rows in sorted(groups.items()):
        row_html = []
        for row in rows:
            kbd_html = " ".join(
                "".join(f"<kbd>{html.escape(part)}</kbd>" for part in step.split("+"))
                for step in row["key"].split(" ")
            )
            row_html.append(
                "<tr>"
                f"<td>{html.escape(row['description'])}</td>"
                f"<td>{kbd_html}</td>"
                f"<td>{html.escape(row['context'])}</td>"
                "</tr>"
            )
        sections.append(
            f"<section><h2>{html.escape(category)}</h2>"
            "<table><thead><tr><th>Action</th><th>Shortcut</th><th>Context</th></tr></thead>"
            f"<tbody>{''.join(row_html)}</tbody></table></section>"
        )
    safe_title = html.escape(title)
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;padding:24px;margin:0}"
        "main{max-width:860px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:24px}"
        "table{width:100%;border-collapse:collapse;margin-bottom:20px}"
        "th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #e2e8f0}"
        "kbd{display:inline-block;padding:2px 6px;margin-right:4px;font-family:monospace;font-size:12px;"
        "background:#f1f5f9;border:1px solid #cbd5e1;border-bottom-width:2px;border-radius:4px}"
        "</style></head><body><main>"
        f"<h1>{safe_title}</h1>{''.join(sections)}</main></body></html>"
    )
    return {"format": "html", "title": title, "categories": len(groups), "content": page}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-kbd-shortcut-audit."""
    args = arguments or {}
    if name == "normalize_keybinding":
        if "binding" not in args:
            raise ValueError("Missing required argument: binding")
        return normalize_keybinding(str(args["binding"]), target_os=str(args.get("target_os", "portable")))
    if name == "audit_shortcut_conflicts":
        if "bindings" not in args:
            raise ValueError("Missing required argument: bindings")
        return audit_shortcut_conflicts(
            args["bindings"],
            target_os=str(args.get("target_os", "win")),
            check_browser=bool(args.get("check_browser", True)),
        )
    if name == "translate_keybindings":
        if "bindings" not in args:
            raise ValueError("Missing required argument: bindings")
        return translate_keybindings(
            args["bindings"],
            source_os=str(args.get("source_os", "mac")),
            target_os=str(args.get("target_os", "win")),
        )
    if name == "export_cheatsheet":
        if "bindings" not in args:
            raise ValueError("Missing required argument: bindings")
        return export_cheatsheet(
            args["bindings"],
            title=str(args.get("title", "Keyboard Shortcuts")),
            fmt=str(args.get("format", "markdown")),
            target_os=str(args.get("target_os", "win")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Keyboard Shortcut & Chord Conflict Auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
