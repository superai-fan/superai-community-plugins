"""Command Palette & Keybinding Registry Engine (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cmd-palette-engine"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rank_commands",
        "description": "Fuzzy-rank commands by query with word-boundary, camelCase, consecutive bonuses, category filtering, and MRU boost.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query string."},
                "commands": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of command objects with id, label, optional category, keywords, keybinding.",
                },
                "mru_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Most-recently-used command IDs (first item gets highest boost).",
                },
                "category": {"type": "string", "description": "Optional category filter."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20},
            },
            "required": ["commands"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "Normalize keybindings and detect hard (same scope) and contextual (different scope) shortcut conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Commands with id, label, keybinding, and optional when/scope.",
                },
            },
            "required": ["commands"],
        },
    },
    {
        "name": "export_palette",
        "description": "Group commands by category and export a JSON palette spec and/or self-contained HTML preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Command Palette"},
                "theme": {"type": "string", "enum": ["dark", "light"], "default": "dark"},
                "format": {"type": "string", "enum": ["json", "html", "both"], "default": "both"},
                "mru_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commands"],
        },
    },
]

_MOD_ALIASES: dict[str, str] = {
    "ctrl": "Ctrl",
    "control": "Ctrl",
    "ctl": "Ctrl",
    "cmd": "Cmd",
    "meta": "Cmd",
    "super": "Cmd",
    "command": "Cmd",
    "alt": "Alt",
    "option": "Alt",
    "opt": "Alt",
    "shift": "Shift",
}
_MOD_ORDER = ("Ctrl", "Cmd", "Alt", "Shift")
_KEY_ALIASES: dict[str, str] = {
    "esc": "Escape",
    "escape": "Escape",
    "enter": "Enter",
    "return": "Enter",
    "ret": "Enter",
    "space": "Space",
    "spacebar": "Space",
    "tab": "Tab",
    "bksp": "Backspace",
    "backspace": "Backspace",
    "del": "Delete",
    "delete": "Delete",
    "up": "ArrowUp",
    "down": "ArrowDown",
    "left": "ArrowLeft",
    "right": "ArrowRight",
}


def normalize_keybinding(binding: str) -> str:
    """Normalize a keybinding or chord sequence such as 'shift+control+k' -> 'Ctrl+Shift+K'."""
    if not isinstance(binding, str):
        raise ValueError("keybinding must be a string")
    raw = binding.strip()
    if not raw:
        return ""
    chords = [part.strip() for part in raw.split() if part.strip()]
    normalized_chords: list[str] = []
    for chord in chords:
        parts = [p.strip() for p in chord.split("+") if p.strip()]
        mods: set[str] = set()
        key_tokens: list[str] = []
        for token in parts:
            low = token.lower()
            if low in _MOD_ALIASES:
                mods.add(_MOD_ALIASES[low])
            elif low in _KEY_ALIASES:
                key_tokens.append(_KEY_ALIASES[low])
            elif len(token) == 1:
                key_tokens.append(token.upper())
            elif low.startswith("f") and low[1:].isdigit():
                key_tokens.append(low.upper())
            else:
                key_tokens.append(token.capitalize())
        ordered = [m for m in _MOD_ORDER if m in mods] + key_tokens
        normalized_chords.append("+".join(ordered))
    return " ".join(normalized_chords)


def fuzzy_score(query: str, text: str) -> tuple[float, list[int]]:
    """Compute subsequence fuzzy score and matched character indices."""
    if not query:
        return 0.0, []
    q = query.strip().lower()
    if not q:
        return 0.0, []
    t = text.lower()
    if len(q) > len(t):
        return -1.0, []

    positions: list[int] = []
    pos = 0
    for ch in q:
        idx = t.find(ch, pos)
        if idx == -1:
            return -1.0, []
        positions.append(idx)
        pos = idx + 1

    score = 0.0
    prev = -2
    for idx in positions:
        score += 10.0
        if idx == 0:
            score += 12.0
        if idx == prev + 1:
            score += 15.0
        if idx > 0 and text[idx - 1] in " -_/:.":
            score += 10.0
        elif idx > 0 and text[idx - 1].islower() and text[idx].isupper():
            score += 8.0
        prev = idx

    # Favor tighter spans and shorter labels
    span = (positions[-1] - positions[0] + 1) if positions else 0
    score -= max(0, span - len(q)) * 1.2
    score -= max(0, len(text) - len(q)) * 0.15
    if t == q:
        score += 40.0
    elif t.startswith(q):
        score += 20.0
    return round(score, 3), positions


def _validate_commands(commands: Any) -> list[dict[str, Any]]:
    if not isinstance(commands, list):
        raise ValueError("commands must be a list of objects")
    validated: list[dict[str, Any]] = []
    for idx, cmd in enumerate(commands):
        if not isinstance(cmd, dict):
            raise ValueError(f"commands[{idx}] must be an object")
        cid = str(cmd.get("id", "")).strip()
        label = str(cmd.get("label", "")).strip()
        if not cid or not label:
            raise ValueError(f"commands[{idx}] requires non-empty 'id' and 'label'")
        validated.append(cmd)
    return validated


def _rank_commands(args: dict[str, Any]) -> dict[str, Any]:
    commands = _validate_commands(args.get("commands"))
    query = str(args.get("query", "") or "")
    category_filter = args.get("category")
    limit = int(args.get("limit", 20))
    if not (1 <= limit <= 200):
        raise ValueError("limit must be between 1 and 200")
    mru_ids = args.get("mru_ids") or []
    if not isinstance(mru_ids, list):
        raise ValueError("mru_ids must be a list of strings")
    mru_boost_map = {str(cid): round(max(2.0, 20.0 - i * 3.0), 2) for i, cid in enumerate(mru_ids)}

    results: list[dict[str, Any]] = []
    for cmd in commands:
        cat = str(cmd.get("category", "General")).strip() or "General"
        if category_filter and cat.lower() != str(category_filter).strip().lower():
            continue
        label = str(cmd["label"])
        cid = str(cmd["id"])
        keywords = cmd.get("keywords") or []
        kw_text = " ".join(str(k) for k in keywords) if isinstance(keywords, list) else ""
        if query.strip():
            lbl_score, positions = fuzzy_score(query, label)
            kw_score, _ = fuzzy_score(query, f"{cat} {kw_text} {cid}")
            best = max(lbl_score, kw_score * 0.7 if kw_score >= 0 else -1.0)
            if best < 0:
                continue
            match_positions = positions if lbl_score >= 0 else []
        else:
            best = 0.0
            match_positions = []

        boost = mru_boost_map.get(cid, 0.0)
        total = round(best + boost, 3)
        raw_kb = str(cmd.get("keybinding", "") or "")
        results.append({
            "id": cid,
            "label": label,
            "category": cat,
            "keybinding": normalize_keybinding(raw_kb) if raw_kb.strip() else "",
            "score": total,
            "base_score": round(best, 3),
            "mru_boost": boost,
            "match_positions": match_positions,
        })

    results.sort(key=lambda item: (-item["score"], item["label"].lower(), item["id"]))
    return {
        "query": query,
        "total_matched": len(results),
        "items": results[:limit],
    }


def _detect_conflicts(args: dict[str, Any]) -> dict[str, Any]:
    commands = _validate_commands(args.get("commands"))
    buckets: dict[str, list[dict[str, str]]] = defaultdict(list)
    for cmd in commands:
        raw_kb = str(cmd.get("keybinding", "") or "").strip()
        if not raw_kb:
            continue
        norm = normalize_keybinding(raw_kb)
        if not norm:
            continue
        scope = str(cmd.get("when", cmd.get("scope", "global")) or "global").strip().lower()
        buckets[norm].append({
            "id": str(cmd["id"]),
            "label": str(cmd["label"]),
            "raw_keybinding": raw_kb,
            "scope": scope or "global",
        })

    conflicts: list[dict[str, Any]] = []
    for binding, entries in sorted(buckets.items()):
        if len(entries) < 2:
            continue
        scopes = [e["scope"] for e in entries]
        severity = "hard" if len(scopes) != len(set(scopes)) else "contextual"
        conflicts.append({
            "keybinding": binding,
            "severity": severity,
            "count": len(entries),
            "commands": entries,
        })

    hard_count = sum(1 for c in conflicts if c["severity"] == "hard")
    return {
        "total_bound": sum(len(v) for v in buckets.values()),
        "conflict_count": len(conflicts),
        "hard_conflicts": hard_count,
        "contextual_conflicts": len(conflicts) - hard_count,
        "conflicts": conflicts,
    }


def _render_palette_html(
    groups: list[dict[str, Any]],
    title: str,
    theme: str,
    conflict_bindings: set[str],
) -> str:
    is_light = theme == "light"
    bg = "#f8fafc" if is_light else "#0f172a"
    panel = "#ffffff" if is_light else "#1e293b"
    fg = "#0f172a" if is_light else "#f1f5f9"
    muted = "#64748b" if is_light else "#94a3b8"
    border = "#e2e8f0" if is_light else "#334155"
    kbd_bg = "#f1f5f9" if is_light else "#0f172a"
    warn = "#b45309" if is_light else "#fbbf24"

    sections: list[str] = []
    for grp in groups:
        rows: list[str] = []
        for item in grp["commands"]:
            kb = item["keybinding"]
            kb_html = ""
            if kb:
                keys = [html.escape(k) for k in kb.replace(" ", " + ").split("+")]
                badge = " conflict" if kb in conflict_bindings else ""
                kb_html = f'<span class="kb{badge}">' + "".join(
                    f"<kbd>{k.strip()}</kbd>" for k in keys
                ) + "</span>"
            rows.append(
                f'<li class="cmd-row"><span class="cmd-label">{html.escape(item["label"])}</span>'
                f'<span class="cmd-id">{html.escape(item["id"])}</span>{kb_html}</li>'
            )
        sections.append(
            f'<section class="grp"><h2>{html.escape(grp["category"])}</h2>'
            f'<ul>{"".join(rows)}</ul></section>'
        )

    return (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title>"
        "<style>"
        f":root{{--bg:{bg};--panel:{panel};--fg:{fg};--muted:{muted};--border:{border};--kbd:{kbd_bg};--warn:{warn};}}"
        "body{margin:0;padding:24px;font-family:system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--fg);}"
        ".palette{max-width:680px;margin:0 auto;background:var(--panel);border:1px solid var(--border);border-radius:12px;overflow:hidden;}"
        ".hdr{padding:14px 18px;border-bottom:1px solid var(--border);font-weight:600;font-size:15px;}"
        ".grp h2{margin:0;padding:10px 18px 6px;font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);}"
        "ul{list-style:none;margin:0;padding:0 0 8px;}"
        ".cmd-row{display:flex;align-items:center;gap:12px;padding:8px 18px;border-top:1px solid transparent;}"
        ".cmd-label{flex:1;font-size:14px;}"
        ".cmd-id{font-size:11px;color:var(--muted);font-family:ui-monospace,monospace;}"
        ".kb{display:inline-flex;gap:4px;}"
        "kbd{background:var(--kbd);border:1px solid var(--border);border-radius:4px;padding:2px 6px;font-size:11px;font-family:ui-monospace,monospace;}"
        ".kb.conflict kbd{border-color:var(--warn);color:var(--warn);}"
        "</style></head><body>"
        f'<div class="palette" role="dialog" aria-label="{html.escape(title)}">'
        f'<div class="hdr">{html.escape(title)}</div>'
        f'{"".join(sections)}</div></body></html>'
    )


def _export_palette(args: dict[str, Any]) -> dict[str, Any]:
    commands = _validate_commands(args.get("commands"))
    title = str(args.get("title", "Command Palette") or "Command Palette")
    theme = str(args.get("theme", "dark") or "dark")
    if theme not in {"dark", "light"}:
        raise ValueError("theme must be 'dark' or 'light'")
    fmt = str(args.get("format", "both") or "both")
    if fmt not in {"json", "html", "both"}:
        raise ValueError("format must be 'json', 'html', or 'both'")
    mru_ids = [str(x) for x in (args.get("mru_ids") or [])]
    mru_order = {cid: idx for idx, cid in enumerate(mru_ids)}

    conflict_report = _detect_conflicts({"commands": commands})
    conflict_bindings = {c["keybinding"] for c in conflict_report["conflicts"]}

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for cmd in commands:
        cat = str(cmd.get("category", "General")).strip() or "General"
        raw_kb = str(cmd.get("keybinding", "") or "")
        grouped[cat].append({
            "id": str(cmd["id"]),
            "label": str(cmd["label"]),
            "keybinding": normalize_keybinding(raw_kb) if raw_kb.strip() else "",
            "scope": str(cmd.get("when", cmd.get("scope", "global")) or "global"),
        })

    groups_list: list[dict[str, Any]] = []
    for cat in sorted(grouped.keys(), key=str.lower):
        items = grouped[cat]
        items.sort(key=lambda c: (mru_order.get(c["id"], 9999), c["label"].lower()))
        groups_list.append({"category": cat, "count": len(items), "commands": items})

    out: dict[str, Any] = {
        "title": title,
        "theme": theme,
        "total_commands": len(commands),
        "conflict_count": conflict_report["conflict_count"],
    }
    if fmt in {"json", "both"}:
        out["spec"] = {"title": title, "groups": groups_list}
    if fmt in {"html", "both"}:
        out["html"] = _render_palette_html(groups_list, title, theme, conflict_bindings)
    return out


_HANDLERS = {
    "rank_commands": _rank_commands,
    "detect_conflicts": _detect_conflicts,
    "export_palette": _export_palette,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured result dictionary."""
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        return {"ok": True, "result": handler(arguments)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Command Palette Engine MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    res = handle_tool(ns.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
