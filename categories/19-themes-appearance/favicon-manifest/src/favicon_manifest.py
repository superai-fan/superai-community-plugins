"""Favicon, Meta-Theme & App-Icon Spec Auditor.

Clean-room pure Python 3.12 stdlib auditor inspecting HTML <head> favicon,
apple-touch-icon, manifest, and light/dark theme-color tags, plus app-icon size
matrices and maskable safe-zone compliance.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-favicon-manifest"

REQUIRED_ICON_SIZES: tuple[str, ...] = ("192x192", "512x512")
RECOMMENDED_HEAD_SIZES: tuple[str, ...] = ("32x32", "180x180")
VALID_HEX_RE = r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_head_tags",
        "description": "Audit HTML <head> markup for favicon, apple-touch-icon, manifest, and light/dark theme-color parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_head": {"type": "string", "description": "HTML head or document markup."},
            },
            "required": ["html_head"],
        },
    },
    {
        "name": "audit_icon_inventory",
        "description": "Validate app-icon manifest entries for required sizes (192x192, 512x512), square aspect ratios, and maskable purpose.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of manifest icon objects ({src, sizes, type, purpose}).",
                },
            },
            "required": ["icons"],
        },
    },
    {
        "name": "generate_head_snippet",
        "description": "Generate modern HTML <head> favicon, touch-icon, manifest, and light/dark theme-color tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "light_color": {"type": "string"},
                "dark_color": {"type": "string"},
                "base_path": {"type": "string", "description": "Relative asset path prefix (default '/')."},
                "manifest_file": {"type": "string", "description": "Manifest filename (default 'site.webmanifest')."},
            },
        },
    },
    {
        "name": "check_maskable_safezone",
        "description": "Verify whether foreground icon artwork fits inside the 80% centered maskable safe-zone circle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icon_size": {"type": "number"},
                "content_size": {"type": "number"},
            },
            "required": ["icon_size", "content_size"],
        },
    },
]


class _HeadTagParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self.metas: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        low = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if low == "link":
            self.links.append(attr_map)
        elif low == "meta":
            self.metas.append(attr_map)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def _norm_hex_check(color: str) -> bool:
    return bool(re.fullmatch(VALID_HEX_RE, color.strip()))


def audit_head_tags(html_head: str) -> dict[str, Any]:
    """Inspect HTML <head> tags for favicons, touch icon, manifest, and theme-color parity."""
    if not isinstance(html_head, str) or not html_head.strip():
        raise ValueError("html_head must be a non-empty string.")
    parser = _HeadTagParser()
    parser.feed(html_head)

    has_svg_icon = False
    has_fallback_icon = False
    has_apple_touch = False
    has_manifest = False
    theme_colors: list[dict[str, str]] = []
    has_color_scheme = False
    findings: list[dict[str, str]] = []

    for link in parser.links:
        rel_tokens = set(link.get("rel", "").lower().split())
        href = link.get("href", "")
        mime = link.get("type", "").lower()
        if "icon" in rel_tokens:
            if mime == "image/svg+xml" or href.lower().endswith(".svg"):
                has_svg_icon = True
            else:
                has_fallback_icon = True
        if "apple-touch-icon" in rel_tokens:
            has_apple_touch = True
        if "manifest" in rel_tokens:
            has_manifest = True

    for meta in parser.metas:
        name = meta.get("name", "").lower()
        content = meta.get("content", "").strip()
        media = meta.get("media", "").lower()
        if name == "theme-color":
            theme_colors.append({"color": content, "media": media})
            if not _norm_hex_check(content):
                findings.append({"code": "invalid_theme_color", "severity": "error", "message": f"Invalid theme-color hex value: {content!r}."})
        elif name == "color-scheme":
            has_color_scheme = True

    has_light_theme = any("light" in tc["media"] or not tc["media"] for tc in theme_colors)
    has_dark_theme = any("dark" in tc["media"] for tc in theme_colors)

    if not has_svg_icon and not has_fallback_icon:
        findings.append({"code": "missing_favicon", "severity": "error", "message": "No <link rel='icon'> favicon declared."})
    elif not has_svg_icon:
        findings.append({"code": "missing_svg_favicon", "severity": "info", "message": "Add a crisp SVG favicon for scalable light/dark support."})
    if not has_apple_touch:
        findings.append({"code": "missing_apple_touch_icon", "severity": "warning", "message": "Missing <link rel='apple-touch-icon'> (180x180 PNG recommended)."})
    if not has_manifest:
        findings.append({"code": "missing_manifest", "severity": "warning", "message": "Missing <link rel='manifest'> web app manifest."})
    if not theme_colors:
        findings.append({"code": "missing_theme_color", "severity": "warning", "message": "Missing <meta name='theme-color'> tags for browser chrome tinting."})
    elif has_light_theme and not has_dark_theme:
        findings.append({"code": "missing_dark_theme_color", "severity": "warning", "message": "Add a dark-mode <meta name='theme-color' media='(prefers-color-scheme: dark)'> tag."})
    if not has_color_scheme:
        findings.append({"code": "missing_color_scheme_meta", "severity": "info", "message": "Add <meta name='color-scheme' content='light dark'> to prevent flash of unstyled controls."})

    penalties = {"error": 25, "warning": 12, "info": 4}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in findings))
    return {
        "score": score,
        "has_svg_icon": has_svg_icon,
        "has_fallback_icon": has_fallback_icon,
        "has_apple_touch_icon": has_apple_touch,
        "has_manifest": has_manifest,
        "has_color_scheme": has_color_scheme,
        "theme_colors": theme_colors,
        "dark_theme_parity": has_light_theme and has_dark_theme,
        "findings": findings,
    }


def audit_icon_inventory(icons: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate manifest icon entries for sizes, square aspect ratio, and maskable purpose."""
    if not isinstance(icons, list) or not icons:
        raise ValueError("icons must be a non-empty list of icon entry dicts.")
    seen_sizes: set[str] = set()
    has_maskable = False
    findings: list[dict[str, str]] = []

    for idx, entry in enumerate(icons):
        if not isinstance(entry, dict):
            findings.append({"code": "invalid_entry", "severity": "error", "message": f"Icon entry #{idx} is not an object."})
            continue
        src = str(entry.get("src", "")).strip()
        sizes = str(entry.get("sizes", "")).strip().lower()
        purpose = str(entry.get("purpose", "any")).lower()
        mime = str(entry.get("type", "")).lower()

        if not src:
            findings.append({"code": "missing_src", "severity": "error", "message": f"Icon entry #{idx} is missing 'src'."})
        if not sizes:
            findings.append({"code": "missing_sizes", "severity": "warning", "message": f"Icon '{src}' is missing 'sizes'."})
        else:
            for tok in sizes.split():
                seen_sizes.add(tok)
                if tok != "any":
                    match = re.fullmatch(r"(\d+)x(\d+)", tok)
                    if not match:
                        findings.append({"code": "bad_size_token", "severity": "warning", "message": f"Unrecognized size '{tok}' in '{src}'."})
                    elif match.group(1) != match.group(2):
                        findings.append({"code": "non_square_icon", "severity": "warning", "message": f"Icon '{src}' size '{tok}' is not square."})
        if "maskable" in purpose:
            has_maskable = True
        if not mime:
            findings.append({"code": "missing_mime", "severity": "info", "message": f"Icon '{src}' should specify MIME 'type' (e.g. image/png)."})

    for req in REQUIRED_ICON_SIZES:
        if req not in seen_sizes:
            findings.append({"code": f"missing_{req}", "severity": "error", "message": f"Missing required manifest icon size {req}."})
    if not has_maskable:
        findings.append({"code": "missing_maskable", "severity": "warning", "message": "Include at least one icon with purpose 'maskable' for adaptive launchers."})

    penalties = {"error": 24, "warning": 10, "info": 3}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in findings))
    return {
        "icon_count": len(icons),
        "sizes_present": sorted(seen_sizes),
        "has_maskable": has_maskable,
        "score": score,
        "ready": all(f["severity"] != "error" for f in findings) and score >= 75,
        "findings": findings,
    }


def check_maskable_safezone(icon_size: float, content_size: float) -> dict[str, Any]:
    """Verify foreground artwork fits inside the 80% centered maskable safe zone."""
    if icon_size <= 0.0 or content_size <= 0.0:
        raise ValueError("icon_size and content_size must be positive.")
    safe_diameter = icon_size * 0.80
    ratio_pct = (content_size / icon_size) * 100.0
    padding_each_side = (icon_size - content_size) * 0.5
    safe = content_size <= safe_diameter + 1e-6
    return {
        "icon_size": round(icon_size, 2),
        "content_size": round(content_size, 2),
        "safe_zone_max": round(safe_diameter, 2),
        "content_pct": round(ratio_pct, 1),
        "padding_per_side": round(padding_each_side, 2),
        "safe": safe,
        "advice": (
            "Fits cleanly inside the 80% maskable safe zone."
            if safe
            else f"Foreground exceeds 80% safe zone ({safe_diameter:g}px max); shrink artwork to avoid launcher clipping."
        ),
    }


def generate_head_snippet(
    light_color: str = "#f8fafc",
    dark_color: str = "#0f172a",
    base_path: str = "/",
    manifest_file: str = "site.webmanifest",
) -> dict[str, Any]:
    """Generate a modern light/dark-aware HTML <head> icon and theme-color block."""
    if not _norm_hex_check(light_color) or not _norm_hex_check(dark_color):
        raise ValueError("light_color and dark_color must be valid hex colors.")
    bp = base_path.strip() or "/"
    if not bp.endswith("/"):
        bp += "/"
    mf = html.escape(manifest_file.strip() or "site.webmanifest", quote=True)
    esc_bp = html.escape(bp, quote=True)
    snippet = "\n".join([
        '<meta name="color-scheme" content="light dark" />',
        f'<meta name="theme-color" content="{light_color.lower()}" media="(prefers-color-scheme: light)" />',
        f'<meta name="theme-color" content="{dark_color.lower()}" media="(prefers-color-scheme: dark)" />',
        f'<link rel="icon" href="{esc_bp}favicon.ico" sizes="32x32" />',
        f'<link rel="icon" href="{esc_bp}icon.svg" type="image/svg+xml" />',
        f'<link rel="apple-touch-icon" href="{esc_bp}apple-touch-icon.png" />',
        f'<link rel="manifest" href="{esc_bp}{mf}" />',
    ])
    return {
        "light_color": light_color.lower(),
        "dark_color": dark_color.lower(),
        "snippet": snippet,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "audit_head_tags":
            data = audit_head_tags(html_head=args["html_head"])
        elif name == "audit_icon_inventory":
            data = audit_icon_inventory(icons=args["icons"])
        elif name == "generate_head_snippet":
            data = generate_head_snippet(
                light_color=args.get("light_color", "#f8fafc"),
                dark_color=args.get("dark_color", "#0f172a"),
                base_path=args.get("base_path", "/"),
                manifest_file=args.get("manifest_file", "site.webmanifest"),
            )
        elif name == "check_maskable_safezone":
            data = check_maskable_safezone(
                icon_size=float(args["icon_size"]),
                content_size=float(args["content_size"]),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Favicon, Meta-Theme & App-Icon Spec Auditor CLI")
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
