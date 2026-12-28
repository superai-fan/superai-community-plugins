#!/usr/bin/env python3
"""Cross-OS Launcher & Alias Config Planner (pure Python 3.12 stdlib).

Validates declarative alias and launcher specifications and renders POSIX
shell aliases, XDG desktop entries, and forward-slash Windows shortcut metadata.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-shortcut-plan"

BS = chr(92)
VALID_TARGET_OS = frozenset({"wsl", "windows", "both"})
VALID_WINDOW_STYLES = frozenset({"normal", "minimized", "maximized"})
RESERVED_SHELL_NAMES = frozenset({
    "cd",
    "exit",
    "export",
    "unset",
    "alias",
    "unalias",
    "source",
    "umask",
    "pwd",
    "read",
    "set",
    "shift",
    "trap",
    "true",
    "false",
})
ALIAS_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
HOTKEY_RE = re.compile(r"^(?:(?:Ctrl|Alt|Shift|Super)\+)+[A-Za-z0-9F]+$", re.IGNORECASE)
WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):(/.*)?$")
MNT_DRIVE_RE = re.compile(r"^/mnt/([A-Za-z])(/.*)?$")
RISKY_SHELL_TOKENS = ("&& rm -rf", "; rm -rf", "| sh", "| bash", "$(")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_launchers",
        "description": (
            "Validate declarative launcher and alias specs for naming rules, "
            "duplicates, reserved shell builtins, hotkey collisions, and /mnt overhead."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "launchers": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["launchers"],
        },
    },
    {
        "name": "render_posix_aliases",
        "description": (
            "Render validated launchers into safely single-quoted POSIX shell "
            "alias or helper-function definitions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "launchers": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "include_header": {"type": "boolean", "default": True},
                "prefer_functions_for_workdir": {"type": "boolean", "default": True},
            },
            "required": ["launchers"],
        },
    },
    {
        "name": "render_desktop_entries",
        "description": (
            "Compile declarative launchers into XDG .desktop entry templates "
            "suitable for Linux and WSLg."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "launchers": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "vendor_prefix": {"type": "string", "default": "superai"},
            },
            "required": ["launchers"],
        },
    },
    {
        "name": "build_windows_metadata",
        "description": (
            "Emit forward-slash Windows shortcut metadata JSON with normalized "
            "paths, hotkeys, window style, and cross-OS mapping hints."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "launchers": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["launchers"],
        },
    },
]


def _norm_slash(value: str) -> str:
    return value.replace(BS, "/").strip()


def _shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _escape_desktop_value(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ").strip()


def _to_posix_mnt(win_path: str) -> str | None:
    slash = _norm_slash(win_path)
    match = WIN_DRIVE_RE.match(slash)
    if not match:
        return None
    drive = match.group(1).lower()
    rest = match.group(2) or ""
    return f"/mnt/{drive}{rest}"


def _to_win_forward(posix_path: str) -> str | None:
    slash = _norm_slash(posix_path)
    match = MNT_DRIVE_RE.match(slash)
    if not match:
        return None
    drive = match.group(1).lower()
    rest = match.group(2) or "/"
    return f"{drive}:{rest}"


def _canonical_hotkey(hotkey: str) -> str:
    parts = [p.strip().capitalize() for p in hotkey.split("+") if p.strip()]
    order = {"Ctrl": 0, "Alt": 1, "Shift": 2, "Super": 3}
    mods = sorted([p for p in parts[:-1]], key=lambda m: (order.get(m, 99), m))
    key = parts[-1].upper() if parts else ""
    return "+".join([*mods, key]) if key else ""


def _launcher_id(name: str, target_os: str) -> str:
    digest = hashlib.sha256(f"{target_os}:{name}".encode("utf-8")).hexdigest()[:8]
    return f"ln-{digest}"


def _normalize_launcher(raw: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Launcher at index {index} must be an object")
    name = str(raw.get("name", "")).strip()
    display_name = str(raw.get("display_name") or name).strip()
    target_os = str(raw.get("target_os", "both")).strip().lower()
    command = str(raw.get("command") or raw.get("target_path") or "").strip()
    target_path = _norm_slash(str(raw.get("target_path") or command))
    working_dir = _norm_slash(str(raw.get("working_dir", "")))
    args_raw = raw.get("args", [])
    args = [str(a) for a in args_raw] if isinstance(args_raw, list) else []
    hotkey = str(raw.get("hotkey", "")).strip()
    icon = _norm_slash(str(raw.get("icon", "")))
    terminal = bool(raw.get("terminal", False))
    description = str(raw.get("description", "")).strip()
    window_style = str(raw.get("window_style", "normal")).strip().lower()
    cats_raw = raw.get("categories", ["Utility"])
    categories = [str(c).strip() for c in cats_raw if str(c).strip()] if isinstance(cats_raw, list) else ["Utility"]

    return {
        "index": index,
        "id": _launcher_id(name or f"item-{index}", target_os),
        "name": name,
        "display_name": display_name or name,
        "target_os": target_os,
        "command": command,
        "target_path": target_path,
        "working_dir": working_dir,
        "args": args,
        "hotkey": hotkey,
        "icon": icon,
        "terminal": terminal,
        "description": description,
        "window_style": window_style,
        "categories": categories or ["Utility"],
    }


def _score_findings(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def audit_launchers(launchers: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate launcher and alias definitions for conflicts and hygiene."""
    if not isinstance(launchers, list):
        raise ValueError("launchers must be a list of objects")

    normalized = [_normalize_launcher(item, i) for i, item in enumerate(launchers)]
    findings: list[dict[str, Any]] = []
    seen_names: dict[tuple[str, str], int] = {}
    seen_hotkeys: dict[str, str] = {}

    for item in normalized:
        name = item["name"]
        if not name or not ALIAS_NAME_RE.match(name):
            findings.append({
                "code": "INVALID_LAUNCHER_NAME",
                "severity": "error",
                "name": name,
                "message": f"Launcher name {name!r} must match {ALIAS_NAME_RE.pattern}.",
            })
        elif name.lower() in RESERVED_SHELL_NAMES:
            findings.append({
                "code": "RESERVED_SHELL_NAME",
                "severity": "error",
                "name": name,
                "message": f"Launcher name {name!r} shadows a POSIX shell builtin.",
            })

        if item["target_os"] not in VALID_TARGET_OS:
            findings.append({
                "code": "INVALID_TARGET_OS",
                "severity": "error",
                "name": name,
                "message": f"target_os {item['target_os']!r} must be one of {sorted(VALID_TARGET_OS)}.",
            })

        if not item["command"]:
            findings.append({
                "code": "MISSING_COMMAND",
                "severity": "error",
                "name": name,
                "message": "Launcher requires a non-empty command or target_path.",
            })

        for token in RISKY_SHELL_TOKENS:
            if token in item["command"]:
                findings.append({
                    "code": "RISKY_COMMAND_PATTERN",
                    "severity": "warning",
                    "name": name,
                    "message": f"Command contains risky shell sequence {token!r}.",
                })

        if item["window_style"] not in VALID_WINDOW_STYLES:
            findings.append({
                "code": "INVALID_WINDOW_STYLE",
                "severity": "warning",
                "name": name,
                "message": f"window_style {item['window_style']!r} is not recognized.",
            })

        if item["working_dir"] and MNT_DRIVE_RE.match(item["working_dir"]) and item["target_os"] in ("wsl", "both"):
            findings.append({
                "code": "MNT_WORKDIR_LATENCY",
                "severity": "info",
                "name": name,
                "message": f"working_dir {item['working_dir']} uses /mnt cross-FS storage.",
            })

        key = (name.lower(), item["target_os"])
        if name and key in seen_names:
            findings.append({
                "code": "DUPLICATE_LAUNCHER_NAME",
                "severity": "error",
                "name": name,
                "message": f"Duplicate launcher {name!r} for target_os={item['target_os']}.",
            })
        elif name:
            seen_names[key] = item["index"]

        if item["hotkey"]:
            if not HOTKEY_RE.match(item["hotkey"]):
                findings.append({
                    "code": "INVALID_HOTKEY",
                    "severity": "warning",
                    "name": name,
                    "message": f"Hotkey {item['hotkey']!r} does not match Modifier+Key syntax.",
                })
            else:
                canon_hk = _canonical_hotkey(item["hotkey"])
                if canon_hk in seen_hotkeys:
                    findings.append({
                        "code": "HOTKEY_COLLISION",
                        "severity": "error",
                        "name": name,
                        "message": f"Hotkey {canon_hk} conflicts with {seen_hotkeys[canon_hk]}.",
                    })
                else:
                    seen_hotkeys[canon_hk] = name

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "total_launchers": len(normalized),
        "valid": severity_counts["error"] == 0,
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score_findings(findings),
    }


def render_posix_aliases(
    launchers: list[dict[str, Any]],
    include_header: bool = True,
    prefer_functions_for_workdir: bool = True,
) -> dict[str, Any]:
    """Compile launchers targeting WSL/both into POSIX shell aliases or functions."""
    if not isinstance(launchers, list):
        raise ValueError("launchers must be a list of objects")

    lines: list[str] = []
    if include_header:
        lines.append("# Generated by superai-win-shortcut-plan (POSIX sh)")
        lines.append("")

    rendered_names: list[str] = []
    skipped: list[str] = []

    for i, raw in enumerate(launchers):
        item = _normalize_launcher(raw, i)
        if item["target_os"] == "windows":
            skipped.append(item["name"])
            continue
        if not item["name"] or not ALIAS_NAME_RE.match(item["name"]) or not item["command"]:
            skipped.append(item["name"] or f"index-{i}")
            continue
        if item["name"].lower() in RESERVED_SHELL_NAMES:
            skipped.append(item["name"])
            continue

        full_cmd = item["command"]
        if item["args"]:
            joined_args = " ".join(_shell_quote(arg) for arg in item["args"])
            full_cmd = f"{full_cmd} {joined_args}"

        if item["working_dir"] and prefer_functions_for_workdir:
            fn_name = item["name"].replace("-", "_")
            if fn_name != item["name"]:
                lines.append(f"alias {item['name']}={_shell_quote(fn_name)}")
            lines.append(f"{fn_name}() {{")
            lines.append(f"  (cd {_shell_quote(item['working_dir'])} && {full_cmd} \"$@\")")
            lines.append("}")
        else:
            cmd_text = (
                f"cd {_shell_quote(item['working_dir'])} && {full_cmd}"
                if item["working_dir"]
                else full_cmd
            )
            lines.append(f"alias {item['name']}={_shell_quote(cmd_text)}")
        rendered_names.append(item["name"])

    return {
        "rendered_count": len(rendered_names),
        "rendered_names": rendered_names,
        "skipped": skipped,
        "script": "\n".join(lines).rstrip() + ("\n" if lines else ""),
    }


def render_desktop_entries(
    launchers: list[dict[str, Any]],
    vendor_prefix: str = "superai",
) -> dict[str, Any]:
    """Generate XDG .desktop template contents for Linux/WSLg launchers."""
    if not isinstance(launchers, list):
        raise ValueError("launchers must be a list of objects")
    prefix = re.sub(r"[^a-z0-9-]", "", vendor_prefix.lower()) or "superai"
    entries: list[dict[str, Any]] = []

    for i, raw in enumerate(launchers):
        item = _normalize_launcher(raw, i)
        if item["target_os"] == "windows" or not item["name"] or not item["command"]:
            continue

        slug = re.sub(r"[^a-z0-9-]", "-", item["name"].lower()).strip("-") or f"app-{i}"
        filename = f"{prefix}-{slug}.desktop"
        exec_parts = [item["command"], *[_shell_quote(a) for a in item["args"]]]
        lines = [
            "[Desktop Entry]",
            "Type=Application",
            "Version=1.5",
            f"Name={_escape_desktop_value(item['display_name'])}",
            f"Comment={_escape_desktop_value(item['description'] or item['display_name'])}",
            f"Exec={' '.join(exec_parts)}",
            f"Terminal={'true' if item['terminal'] else 'false'}",
            f"Categories={';'.join(item['categories'])};",
        ]
        if item["working_dir"]:
            lines.append(f"Path={_escape_desktop_value(item['working_dir'])}")
        if item["icon"]:
            lines.append(f"Icon={_escape_desktop_value(item['icon'])}")
        entries.append({
            "name": item["name"],
            "filename": filename,
            "content": "\n".join(lines) + "\n",
        })

    return {
        "entry_count": len(entries),
        "entries": entries,
    }


def build_windows_metadata(launchers: list[dict[str, Any]]) -> dict[str, Any]:
    """Emit normalized forward-slash Windows shortcut metadata JSON."""
    if not isinstance(launchers, list):
        raise ValueError("launchers must be a list of objects")

    shortcuts: list[dict[str, Any]] = []
    for i, raw in enumerate(launchers):
        item = _normalize_launcher(raw, i)
        if item["target_os"] == "wsl":
            continue

        target = item["target_path"]
        win_target = _to_win_forward(target) or target
        workdir = item["working_dir"]
        win_workdir = _to_win_forward(workdir) or workdir
        wsl_target = _to_posix_mnt(win_target) if WIN_DRIVE_RE.match(win_target) else target

        shortcuts.append({
            "shortcut_id": item["id"],
            "name": item["name"],
            "display_name": item["display_name"],
            "target_path": win_target,
            "working_dir": win_workdir,
            "arguments": item["args"],
            "icon_path": _to_win_forward(item["icon"]) or item["icon"],
            "hotkey": _canonical_hotkey(item["hotkey"]) if item["hotkey"] else "",
            "window_style": item["window_style"] if item["window_style"] in VALID_WINDOW_STYLES else "normal",
            "description": item["description"],
            "cross_os_note": (
                f"WSL equivalent path: {wsl_target}"
                if wsl_target != win_target
                else "Direct forward-slash path metadata (no drive translation needed)."
            ),
        })

    return {
        "schema_version": "1.0",
        "path_style": "forward_slash",
        "shortcut_count": len(shortcuts),
        "shortcuts": shortcuts,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the launcher planner."""
    args = arguments or {}
    if name == "audit_launchers":
        return audit_launchers(launchers=args["launchers"])
    if name == "render_posix_aliases":
        return render_posix_aliases(
            launchers=args["launchers"],
            include_header=bool(args.get("include_header", True)),
            prefer_functions_for_workdir=bool(args.get("prefer_functions_for_workdir", True)),
        )
    if name == "render_desktop_entries":
        return render_desktop_entries(
            launchers=args["launchers"],
            vendor_prefix=args.get("vendor_prefix", "superai"),
        )
    if name == "build_windows_metadata":
        return build_windows_metadata(launchers=args["launchers"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Launcher & Alias Config Planner")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
