"""Cross-Terminal Color Theme Porter.

Clean-room pure Python 3.12 stdlib theme compiler supporting Base16, Windows
Terminal JSON, Alacritty TOML, Ghostty, Kitty, WezTerm, and VS Code workbench
JSON formats, plus WCAG 2.1 ANSI foreground/background contrast auditing.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from typing import Any

PLUGIN_ID = "superai-terminal-theme-port"

BASE16_KEYS: tuple[str, ...] = tuple(f"base{i:02X}" for i in range(16))

SUPPORTED_FORMATS: tuple[str, ...] = (
    "base16",
    "windows_terminal",
    "alacritty",
    "ghostty",
    "kitty",
    "wezterm",
    "vscode",
)

# Standard ANSI 0..15 names used by Windows Terminal and VS Code.
ANSI_NAMES: tuple[str, ...] = (
    "black",
    "red",
    "green",
    "yellow",
    "blue",
    "magenta",
    "cyan",
    "white",
    "brightBlack",
    "brightRed",
    "brightGreen",
    "brightYellow",
    "brightBlue",
    "brightMagenta",
    "brightCyan",
    "brightWhite",
)

WT_KEYS: tuple[str, ...] = (
    "black",
    "red",
    "green",
    "yellow",
    "blue",
    "purple",
    "cyan",
    "white",
    "brightBlack",
    "brightRed",
    "brightGreen",
    "brightYellow",
    "brightBlue",
    "brightPurple",
    "brightCyan",
    "brightWhite",
)

VSCODE_ANSI_KEYS: tuple[str, ...] = (
    "terminal.ansiBlack",
    "terminal.ansiRed",
    "terminal.ansiGreen",
    "terminal.ansiYellow",
    "terminal.ansiBlue",
    "terminal.ansiMagenta",
    "terminal.ansiCyan",
    "terminal.ansiWhite",
    "terminal.ansiBrightBlack",
    "terminal.ansiBrightRed",
    "terminal.ansiBrightGreen",
    "terminal.ansiBrightYellow",
    "terminal.ansiBrightBlue",
    "terminal.ansiBrightMagenta",
    "terminal.ansiBrightCyan",
    "terminal.ansiBrightWhite",
)

# Canonical Base16-to-ANSI 16 slot mapping.
ANSI_TO_BASE16: tuple[str, ...] = (
    "base00",  # 0 black
    "base08",  # 1 red
    "base0B",  # 2 green
    "base0A",  # 3 yellow
    "base0D",  # 4 blue
    "base0E",  # 5 magenta
    "base0C",  # 6 cyan
    "base05",  # 7 white
    "base03",  # 8 brightBlack
    "base08",  # 9 brightRed
    "base0B",  # 10 brightGreen
    "base0A",  # 11 brightYellow
    "base0D",  # 12 brightBlue
    "base0E",  # 13 brightMagenta
    "base0C",  # 14 brightCyan
    "base07",  # 15 brightWhite
)

DEFAULT_BASE16_THEME: dict[str, Any] = {
    "scheme": "Slate Harbor Dark",
    "author": "SuperAI Community",
    "palette": {
        "base00": "#1a1f29",
        "base01": "#232a36",
        "base02": "#2f3848",
        "base03": "#6c7a93",
        "base04": "#95a3bc",
        "base05": "#dce3ee",
        "base06": "#eef2f8",
        "base07": "#f8fafc",
        "base08": "#f07178",
        "base09": "#f7a26c",
        "base0A": "#ffd166",
        "base0B": "#80d49b",
        "base0C": "#6cd4e3",
        "base0D": "#7aa2f7",
        "base0E": "#c792ea",
        "base0F": "#d48ca6",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_theme",
        "description": "Parse a color theme from any supported terminal/editor format and emit it to a target format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "target_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "content": {
                    "description": "Theme text (TOML/YAML/config/JSON) or JSON object matching source_format.",
                },
                "scheme": {"type": "string", "description": "Optional theme display name override."},
                "author": {"type": "string", "description": "Optional author metadata override."},
            },
            "required": ["source_format", "target_format", "content"],
        },
    },
    {
        "name": "export_bundle",
        "description": "Convert one theme into multiple terminal/editor formats in a single call.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "targets": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                },
                "content": {"description": "Source theme text or JSON object."},
            },
            "required": ["source_format", "content"],
        },
    },
    {
        "name": "audit_theme_contrast",
        "description": "Audit WCAG 2.1 contrast ratios for foreground, cursor, selection, and ANSI 0-15 colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_format": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                "content": {"description": "Source theme text or object (defaults to Slate Harbor Dark)."},
                "min_ratio": {"type": "number", "description": "Minimum acceptable WCAG ratio (default 4.5)."},
                "suggest_fixes": {"type": "boolean", "description": "Compute adjusted hex suggestions for failing colors."},
            },
        },
    },
    {
        "name": "list_formats",
        "description": "List supported theme formats, ANSI-to-Base16 mappings, and sample Base16 palette.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _normalize_hex(raw: str) -> str:
    if not isinstance(raw, str):
        raise ValueError(f"Expected hex color string, got {type(raw).__name__}.")
    cleaned = raw.strip().strip('"').strip("'")
    if cleaned.lower().startswith("0x"):
        cleaned = cleaned[2:]
    if cleaned.startswith("#"):
        cleaned = cleaned[1:]
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) == 8:
        cleaned = cleaned[:6]
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color: {raw!r}")
    try:
        int(cleaned, 16)
    except ValueError as exc:
        raise ValueError(f"Invalid hex color digits: {raw!r}") from exc
    return f"#{cleaned.lower()}"


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    norm = _normalize_hex(hex_color)
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    clamped = [max(0, min(255, int(round(c)))) for c in (r, g, b)]
    return "#{:02x}{:02x}{:02x}".format(*clamped)


def _relative_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    channels: list[float] = []
    for raw in (r, g, b):
        s = raw / 255.0
        channels.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast_ratio(fg: str, bg: str) -> float:
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _wcag_grade(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA_LARGE"
    return "FAIL"


def _mix_hex(source: str, target: str, weight: float) -> str:
    sr, sg, sb = _hex_to_rgb(source)
    tr, tg, tb = _hex_to_rgb(target)
    w = max(0.0, min(1.0, weight))
    return _rgb_to_hex(sr + (tr - sr) * w, sg + (tg - sg) * w, sb + (tb - sb) * w)


def _suggest_accessible_color(fg: str, bg: str, min_ratio: float) -> str:
    if _contrast_ratio(fg, bg) >= min_ratio:
        return _normalize_hex(fg)
    bg_lum = _relative_luminance(bg)
    target = "#ffffff" if bg_lum < 0.5 else "#000000"
    low, high = 0.0, 1.0
    best = target
    for _ in range(18):
        mid = (low + high) * 0.5
        candidate = _mix_hex(fg, target, mid)
        if _contrast_ratio(candidate, bg) >= min_ratio:
            best = candidate
            high = mid
        else:
            low = mid
    return best


def _build_canonical_theme(
    scheme: str,
    author: str,
    palette_overrides: dict[str, str],
    ansi_overrides: dict[int, str] | None = None,
    foreground: str | None = None,
    background: str | None = None,
    cursor: str | None = None,
    selection_bg: str | None = None,
    selection_fg: str | None = None,
) -> dict[str, Any]:
    palette = dict(DEFAULT_BASE16_THEME["palette"])
    for key, value in palette_overrides.items():
        canon_key = key.strip()
        if len(canon_key) == 6 and canon_key.lower().startswith("base"):
            canon_key = "base" + canon_key[4:].upper()
        if canon_key in BASE16_KEYS:
            palette[canon_key] = _normalize_hex(value)

    if background:
        palette["base00"] = _normalize_hex(background)
    if foreground:
        palette["base05"] = _normalize_hex(foreground)
    if selection_bg:
        palette["base02"] = _normalize_hex(selection_bg)

    ansi: list[str] = [palette[key] for key in ANSI_TO_BASE16]
    if ansi_overrides:
        for idx, value in ansi_overrides.items():
            if 0 <= idx < 16:
                norm = _normalize_hex(value)
                ansi[idx] = norm
                if idx == 0 and not background:
                    palette["base00"] = norm
                elif idx in (1, 2, 3, 4, 5, 6):
                    palette[ANSI_TO_BASE16[idx]] = norm
                elif idx == 8:
                    palette["base03"] = norm
                elif idx == 15:
                    palette["base07"] = norm

    bg_hex = _normalize_hex(background) if background else palette["base00"]
    fg_hex = _normalize_hex(foreground) if foreground else palette["base05"]
    cur_hex = _normalize_hex(cursor) if cursor else fg_hex
    sel_bg_hex = _normalize_hex(selection_bg) if selection_bg else palette["base02"]
    sel_fg_hex = _normalize_hex(selection_fg) if selection_fg else fg_hex
    variant = "light" if _relative_luminance(bg_hex) >= 0.45 else "dark"

    return {
        "scheme": scheme.strip() or "Untitled Theme",
        "author": author.strip() or "SuperAI Community",
        "variant": variant,
        "background": bg_hex,
        "foreground": fg_hex,
        "cursor": cur_hex,
        "selection_background": sel_bg_hex,
        "selection_foreground": sel_fg_hex,
        "palette": palette,
        "ansi": ansi,
    }


def _parse_base16(content: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(content, dict):
        scheme = str(content.get("scheme") or content.get("name") or "Base16 Theme")
        author = str(content.get("author") or "SuperAI Community")
        raw_palette = content.get("palette") if isinstance(content.get("palette"), dict) else content
        overrides = {k: str(v) for k, v in raw_palette.items() if k.lower().startswith("base") and len(k) == 6}
        return _build_canonical_theme(scheme, author, overrides)

    scheme = "Base16 Theme"
    author = "SuperAI Community"
    overrides = {}
    for line in content.splitlines():
        stripped = line.split("#", 1)[0].strip() if ":" in line and not _looks_like_hex_value(line) else line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, val = stripped.split(":", 1)
        clean_key = key.strip()
        clean_val = val.strip().strip('"').strip("'")
        if clean_key == "scheme":
            scheme = clean_val
        elif clean_key == "author":
            author = clean_val
        elif clean_key.lower().startswith("base") and len(clean_key) == 6:
            overrides[clean_key] = clean_val
    return _build_canonical_theme(scheme, author, overrides)


def _looks_like_hex_value(line: str) -> bool:
    _, after = line.split(":", 1)
    token = after.strip().strip('"').strip("'")
    return token.startswith("#") and len(token) in (4, 7, 9)


def _parse_windows_terminal(content: str | dict[str, Any]) -> dict[str, Any]:
    data = json.loads(content) if isinstance(content, str) else content
    if not isinstance(data, dict):
        raise ValueError("Windows Terminal theme must be a JSON object.")
    ansi_map = {idx: str(data[key]) for idx, key in enumerate(WT_KEYS) if key in data}
    return _build_canonical_theme(
        scheme=str(data.get("name", "Windows Terminal Theme")),
        author="Windows Terminal",
        palette_overrides={},
        ansi_overrides=ansi_map,
        foreground=data.get("foreground"),
        background=data.get("background"),
        cursor=data.get("cursorColor"),
        selection_bg=data.get("selectionBackground"),
    )


def _parse_alacritty(content: str | dict[str, Any]) -> dict[str, Any]:
    data = tomllib.loads(content) if isinstance(content, str) else content
    colors = data.get("colors", data)
    primary = colors.get("primary", {})
    normal = colors.get("normal", {})
    bright = colors.get("bright", {})
    cursor_cfg = colors.get("cursor", {})
    sel_cfg = colors.get("selection", {})

    ansi_map: dict[int, str] = {}
    for idx in range(8):
        name = ANSI_NAMES[idx]
        if name in normal:
            ansi_map[idx] = str(normal[name])
        if name in bright:
            ansi_map[idx + 8] = str(bright[name])
    return _build_canonical_theme(
        scheme=str(data.get("name", "Alacritty Theme")),
        author="Alacritty",
        palette_overrides={},
        ansi_overrides=ansi_map,
        foreground=primary.get("foreground"),
        background=primary.get("background"),
        cursor=cursor_cfg.get("cursor") if isinstance(cursor_cfg, dict) else None,
        selection_bg=sel_cfg.get("background") if isinstance(sel_cfg, dict) else None,
        selection_fg=sel_cfg.get("text") if isinstance(sel_cfg, dict) else None,
    )


def _parse_ghostty(content: str | dict[str, Any]) -> dict[str, Any]:
    if not isinstance(content, str):
        raise ValueError("Ghostty theme content must be config text.")
    ansi_map: dict[int, str] = {}
    props: dict[str, str] = {}
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        clean_key = key.strip()
        clean_val = val.strip()
        if clean_key == "palette" and "=" in clean_val:
            idx_raw, hex_raw = clean_val.split("=", 1)
            ansi_map[int(idx_raw.strip())] = hex_raw.strip()
        else:
            props[clean_key] = clean_val
    return _build_canonical_theme(
        scheme=props.get("theme", "Ghostty Theme"),
        author="Ghostty",
        palette_overrides={},
        ansi_overrides=ansi_map,
        foreground=props.get("foreground"),
        background=props.get("background"),
        cursor=props.get("cursor-color"),
        selection_bg=props.get("selection-background"),
        selection_fg=props.get("selection-foreground"),
    )


def _parse_kitty(content: str | dict[str, Any]) -> dict[str, Any]:
    if not isinstance(content, str):
        raise ValueError("Kitty theme content must be config text.")
    ansi_map: dict[int, str] = {}
    props: dict[str, str] = {}
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) < 2:
            continue
        key, val = parts[0], parts[1]
        if key.startswith("color") and key[5:].isdigit():
            ansi_map[int(key[5:])] = val
        else:
            props[key] = val
    return _build_canonical_theme(
        scheme=props.get("name", "Kitty Theme"),
        author="Kitty",
        palette_overrides={},
        ansi_overrides=ansi_map,
        foreground=props.get("foreground"),
        background=props.get("background"),
        cursor=props.get("cursor"),
        selection_bg=props.get("selection_background"),
        selection_fg=props.get("selection_foreground"),
    )


def _parse_wezterm(content: str | dict[str, Any]) -> dict[str, Any]:
    data = tomllib.loads(content) if isinstance(content, str) else content
    colors = data.get("colors", data)
    metadata = data.get("metadata", {})
    ansi_list = colors.get("ansi", [])
    bright_list = colors.get("brights", [])
    ansi_map: dict[int, str] = {}
    for idx, val in enumerate(ansi_list[:8]):
        ansi_map[idx] = str(val)
    for idx, val in enumerate(bright_list[:8]):
        ansi_map[idx + 8] = str(val)
    return _build_canonical_theme(
        scheme=str(metadata.get("name", "WezTerm Theme")),
        author=str(metadata.get("author", "WezTerm")),
        palette_overrides={},
        ansi_overrides=ansi_map,
        foreground=colors.get("foreground"),
        background=colors.get("background"),
        cursor=colors.get("cursor_bg"),
        selection_bg=colors.get("selection_bg"),
        selection_fg=colors.get("selection_fg"),
    )


def _parse_vscode(content: str | dict[str, Any]) -> dict[str, Any]:
    data = json.loads(content) if isinstance(content, str) else content
    if not isinstance(data, dict):
        raise ValueError("VS Code theme must be a JSON object.")
    colors = data.get("colors", {})
    ansi_map = {idx: str(colors[key]) for idx, key in enumerate(VSCODE_ANSI_KEYS) if key in colors}
    return _build_canonical_theme(
        scheme=str(data.get("name", "VS Code Theme")),
        author="VS Code",
        palette_overrides={},
        ansi_overrides=ansi_map,
        foreground=colors.get("terminal.foreground") or colors.get("editor.foreground"),
        background=colors.get("terminal.background") or colors.get("editor.background"),
        cursor=colors.get("terminalCursor.foreground") or colors.get("editorCursor.foreground"),
        selection_bg=colors.get("terminal.selectionBackground") or colors.get("editor.selectionBackground"),
    )


def parse_theme(source_format: str, content: str | dict[str, Any]) -> dict[str, Any]:
    """Parse any supported terminal/editor theme into canonical Base16 form."""
    if source_format == "base16":
        return _parse_base16(content)
    if source_format == "windows_terminal":
        return _parse_windows_terminal(content)
    if source_format == "alacritty":
        return _parse_alacritty(content)
    if source_format == "ghostty":
        return _parse_ghostty(content)
    if source_format == "kitty":
        return _parse_kitty(content)
    if source_format == "wezterm":
        return _parse_wezterm(content)
    if source_format == "vscode":
        return _parse_vscode(content)
    raise ValueError(f"Unsupported source_format: {source_format!r}")


def emit_theme(theme: dict[str, Any], target_format: str) -> str:
    """Serialize canonical theme dict to the requested target format."""
    ansi: list[str] = theme["ansi"]
    pal: dict[str, str] = theme["palette"]
    scheme = theme["scheme"]
    author = theme["author"]
    bg = theme["background"]
    fg = theme["foreground"]
    cur = theme["cursor"]
    sel_bg = theme["selection_background"]
    sel_fg = theme["selection_foreground"]

    if target_format == "base16":
        lines = [f'scheme: "{scheme}"', f'author: "{author}"']
        for key in BASE16_KEYS:
            lines.append(f'{key}: "{pal[key][1:]}"')
        return "\n".join(lines)

    if target_format == "windows_terminal":
        wt: dict[str, str] = {
            "name": scheme,
            "background": bg.upper(),
            "foreground": fg.upper(),
            "cursorColor": cur.upper(),
            "selectionBackground": sel_bg.upper(),
        }
        for idx, key in enumerate(WT_KEYS):
            wt[key] = ansi[idx].upper()
        return json.dumps(wt, indent=2)

    if target_format == "alacritty":
        lines = [
            f"# {scheme} — {author}",
            "[colors.primary]",
            f'background = "{bg}"',
            f'foreground = "{fg}"',
            "",
            "[colors.cursor]",
            f'text = "{bg}"',
            f'cursor = "{cur}"',
            "",
            "[colors.selection]",
            f'text = "{sel_fg}"',
            f'background = "{sel_bg}"',
            "",
            "[colors.normal]",
        ]
        for idx in range(8):
            lines.append(f'{ANSI_NAMES[idx]} = "{ansi[idx]}"')
        lines.extend(["", "[colors.bright]"])
        for idx in range(8):
            lines.append(f'{ANSI_NAMES[idx]} = "{ansi[idx + 8]}"')
        return "\n".join(lines)

    if target_format == "ghostty":
        lines = [
            f"# {scheme} — {author}",
            f"background = {bg}",
            f"foreground = {fg}",
            f"cursor-color = {cur}",
            f"cursor-text = {bg}",
            f"selection-background = {sel_bg}",
            f"selection-foreground = {sel_fg}",
        ]
        for idx in range(16):
            lines.append(f"palette = {idx}={ansi[idx]}")
        return "\n".join(lines)

    if target_format == "kitty":
        lines = [
            f"# {scheme} — {author}",
            f"foreground {fg}",
            f"background {bg}",
            f"cursor {cur}",
            f"cursor_text_color {bg}",
            f"selection_foreground {sel_fg}",
            f"selection_background {sel_bg}",
        ]
        for idx in range(16):
            lines.append(f"color{idx} {ansi[idx]}")
        return "\n".join(lines)

    if target_format == "wezterm":
        normal_vals = ", ".join(f'"{c}"' for c in ansi[:8])
        bright_vals = ", ".join(f'"{c}"' for c in ansi[8:16])
        return "\n".join(
            [
                "[metadata]",
                f'name = "{scheme}"',
                f'author = "{author}"',
                "",
                "[colors]",
                f'foreground = "{fg}"',
                f'background = "{bg}"',
                f'cursor_bg = "{cur}"',
                f'cursor_border = "{cur}"',
                f'cursor_fg = "{bg}"',
                f'selection_bg = "{sel_bg}"',
                f'selection_fg = "{sel_fg}"',
                f"ansi = [{normal_vals}]",
                f"brights = [{bright_vals}]",
            ]
        )

    if target_format == "vscode":
        colors: dict[str, str] = {
            "editor.background": bg,
            "editor.foreground": fg,
            "editorCursor.foreground": cur,
            "editor.selectionBackground": sel_bg,
            "terminal.background": bg,
            "terminal.foreground": fg,
            "terminalCursor.foreground": cur,
            "terminal.selectionBackground": sel_bg,
        }
        for idx, key in enumerate(VSCODE_ANSI_KEYS):
            colors[key] = ansi[idx]
        payload = {"name": scheme, "type": theme["variant"], "colors": colors}
        return json.dumps(payload, indent=2)

    raise ValueError(f"Unsupported target_format: {target_format!r}")


def convert_theme(
    source_format: str,
    target_format: str,
    content: str | dict[str, Any],
    scheme: str | None = None,
    author: str | None = None,
) -> dict[str, Any]:
    """Convert a theme from source_format to target_format."""
    canonical = parse_theme(source_format, content)
    if scheme:
        canonical["scheme"] = scheme
    if author:
        canonical["author"] = author
    rendered = emit_theme(canonical, target_format)
    return {
        "scheme": canonical["scheme"],
        "variant": canonical["variant"],
        "source_format": source_format,
        "target_format": target_format,
        "output": rendered,
    }


def export_bundle(
    source_format: str,
    content: str | dict[str, Any],
    targets: list[str] | None = None,
) -> dict[str, Any]:
    """Export a single theme into multiple target formats."""
    canonical = parse_theme(source_format, content)
    target_list = targets if targets else [fmt for fmt in SUPPORTED_FORMATS if fmt != source_format]
    outputs = {fmt: emit_theme(canonical, fmt) for fmt in target_list}
    return {
        "scheme": canonical["scheme"],
        "variant": canonical["variant"],
        "count": len(outputs),
        "outputs": outputs,
    }


def audit_theme_contrast(
    source_format: str = "base16",
    content: str | dict[str, Any] | None = None,
    min_ratio: float = 4.5,
    suggest_fixes: bool = True,
) -> dict[str, Any]:
    """Audit foreground, cursor, selection, and ANSI 0-15 WCAG contrast."""
    if min_ratio <= 1.0 or min_ratio > 21.0:
        raise ValueError("min_ratio must be in (1.0, 21.0].")
    canonical = parse_theme(source_format, content if content is not None else DEFAULT_BASE16_THEME)
    bg = canonical["background"]

    checks: list[dict[str, Any]] = []
    targets: list[tuple[str, str, str]] = [
        ("foreground", canonical["foreground"], bg),
        ("cursor", canonical["cursor"], bg),
        ("selection_text", canonical["selection_foreground"], canonical["selection_background"]),
    ]
    for idx in range(16):
        targets.append((f"ansi_{idx}_{ANSI_NAMES[idx]}", canonical["ansi"][idx], bg))

    passed = 0
    failures: list[dict[str, Any]] = []
    for slot, fg_hex, bg_hex in targets:
        ratio = _contrast_ratio(fg_hex, bg_hex)
        grade = _wcag_grade(ratio)
        ok = ratio >= min_ratio
        if ok:
            passed += 1
        entry: dict[str, Any] = {
            "slot": slot,
            "foreground": fg_hex,
            "background": bg_hex,
            "ratio": round(ratio, 3),
            "grade": grade,
            "passes": ok,
        }
        if not ok and suggest_fixes:
            entry["suggested_foreground"] = _suggest_accessible_color(fg_hex, bg_hex, min_ratio)
        checks.append(entry)
        if not ok:
            failures.append(entry)

    return {
        "scheme": canonical["scheme"],
        "variant": canonical["variant"],
        "background": bg,
        "min_ratio": min_ratio,
        "total_checks": len(checks),
        "passed_count": passed,
        "failed_count": len(failures),
        "pass_rate_pct": round((passed / len(checks)) * 100.0, 1),
        "failures": failures,
        "checks": checks,
    }


def list_formats() -> dict[str, Any]:
    """Return supported formats, ANSI-to-Base16 mapping, and default sample."""
    return {
        "formats": list(SUPPORTED_FORMATS),
        "ansi_to_base16": {f"{idx}_{ANSI_NAMES[idx]}": BASE_KEY for idx, BASE_KEY in enumerate(ANSI_TO_BASE16)},
        "sample_base16": DEFAULT_BASE16_THEME,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool call by name."""
    args = arguments or {}
    try:
        if name == "convert_theme":
            data = convert_theme(
                source_format=args["source_format"],
                target_format=args["target_format"],
                content=args["content"],
                scheme=args.get("scheme"),
                author=args.get("author"),
            )
        elif name == "export_bundle":
            data = export_bundle(
                source_format=args["source_format"],
                content=args["content"],
                targets=args.get("targets"),
            )
        elif name == "audit_theme_contrast":
            data = audit_theme_contrast(
                source_format=args.get("source_format", "base16"),
                content=args.get("content"),
                min_ratio=float(args.get("min_ratio", 4.5)),
                suggest_fixes=bool(args.get("suggest_fixes", True)),
            )
        elif name == "list_formats":
            data = list_formats()
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError, tomllib.TOMLDecodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Terminal Color Theme Porter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
