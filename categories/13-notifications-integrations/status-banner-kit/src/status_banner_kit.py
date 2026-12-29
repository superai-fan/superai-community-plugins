"""In-App Banner & Outage Notice HTML Kit (superai-status-banner-kit).

Pure Python 3.12 standard-library compiler producing accessible zero-CDN HTML
and CSS in-app banners for outage, maintenance, warning, and info notices with
ARIA live roles, dismiss rules, and light/dark-mode parity.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-status-banner-kit"

LEVEL_STYLES: dict[str, dict[str, Any]] = {
    "outage": {
        "rank": 4,
        "role": "alert",
        "aria_live": "assertive",
        "light_bg": "#fef2f2",
        "light_fg": "#991b1b",
        "light_border": "#fca5a5",
        "dark_bg": "#450a0a",
        "dark_fg": "#fecaca",
        "dark_border": "#b91c1c",
        "default_dismissible": False,
    },
    "warning": {
        "rank": 3,
        "role": "alert",
        "aria_live": "polite",
        "light_bg": "#fffbeb",
        "light_fg": "#92400e",
        "light_border": "#fcd34d",
        "dark_bg": "#451a03",
        "dark_fg": "#fde68a",
        "dark_border": "#b45309",
        "default_dismissible": True,
    },
    "maintenance": {
        "rank": 2,
        "role": "status",
        "aria_live": "polite",
        "light_bg": "#eff6ff",
        "light_fg": "#1e40af",
        "light_border": "#93c5fd",
        "dark_bg": "#172554",
        "dark_fg": "#bfdbfe",
        "dark_border": "#1d4ed8",
        "default_dismissible": True,
    },
    "info": {
        "rank": 1,
        "role": "status",
        "aria_live": "polite",
        "light_bg": "#f0fdf4",
        "light_fg": "#166534",
        "light_border": "#86efac",
        "dark_bg": "#052e16",
        "dark_fg": "#bbf7d0",
        "dark_border": "#15803d",
        "default_dismissible": True,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_status_banner",
        "description": "Compile a banner notice spec into accessible zero-CDN HTML and CSS with light/dark parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "level": {"type": "string", "enum": list(LEVEL_STYLES.keys()), "default": "info"},
                "title": {"type": "string"},
                "message": {"type": "string", "default": ""},
                "banner_id": {"type": "string", "default": "banner-1"},
                "dismissible": {"type": "boolean"},
                "cta_label": {"type": "string", "default": ""},
                "cta_url": {"type": "string", "default": ""},
                "theme": {"type": "string", "enum": ["auto", "light", "dark"], "default": "auto"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "audit_banner_spec",
        "description": "Validate banner spec length, ARIA semantics, dismiss policy safety for outages, and CTA URL scheme.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "level": {"type": "string", "default": "info"},
                "title": {"type": "string"},
                "message": {"type": "string", "default": ""},
                "dismissible": {"type": "boolean"},
                "cta_label": {"type": "string", "default": ""},
                "cta_url": {"type": "string", "default": ""},
            },
            "required": ["title"],
        },
    },
    {
        "name": "render_banner_stack",
        "description": "Sort and render multiple active banners by severity priority respecting a visible stack limit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "banners": {"type": "array", "items": {"type": "object"}},
                "max_visible": {"type": "integer", "minimum": 1, "maximum": 10, "default": 2},
                "theme": {"type": "string", "enum": ["auto", "light", "dark"], "default": "auto"},
            },
            "required": ["banners"],
        },
    },
    {
        "name": "build_banner_theme_css",
        "description": "Generate reusable light and dark CSS custom properties for outage, warning, maintenance, and info banners.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def build_banner_theme_css() -> dict[str, Any]:
    """Emit reusable light/dark CSS tokens for all banner severity levels."""
    light_lines = [":root {"]
    dark_lines = ["@media (prefers-color-scheme: dark) {", "  :root {"]
    for level, st in LEVEL_STYLES.items():
        light_lines.append(f"  --banner-{level}-bg: {st['light_bg']};")
        light_lines.append(f"  --banner-{level}-fg: {st['light_fg']};")
        light_lines.append(f"  --banner-{level}-border: {st['light_border']};")
        dark_lines.append(f"    --banner-{level}-bg: {st['dark_bg']};")
        dark_lines.append(f"    --banner-{level}-fg: {st['dark_fg']};")
        dark_lines.append(f"    --banner-{level}-border: {st['dark_border']};")
    light_lines.append("}")
    dark_lines.extend(["  }", "}"])
    css = "\n".join(light_lines + ["", *dark_lines])
    return {"levels": list(LEVEL_STYLES.keys()), "css": css}


def audit_banner_spec(
    title: str,
    level: str = "info",
    message: str = "",
    dismissible: bool | None = None,
    cta_label: str = "",
    cta_url: str = "",
) -> dict[str, Any]:
    """Audit banner specification for copy, dismiss safety, and URL hygiene."""
    lvl = str(level or "info").strip().lower()
    if lvl not in LEVEL_STYLES:
        raise ValueError(f"Unsupported level: {level!r}; expected {sorted(LEVEL_STYLES)}")
    clean_title = str(title or "").strip()
    clean_msg = str(message or "").strip()
    errors: list[str] = []
    warnings: list[str] = []

    if not clean_title:
        errors.append("title must be non-empty")
    elif len(clean_title) > 80:
        warnings.append(f"title ({len(clean_title)} chars) exceeds recommended 80-char limit")
    if len(clean_msg) > 220:
        warnings.append(f"message ({len(clean_msg)} chars) exceeds recommended 220-char limit")

    eff_dismiss = LEVEL_STYLES[lvl]["default_dismissible"] if dismissible is None else bool(dismissible)
    if lvl == "outage" and eff_dismiss:
        warnings.append("outage banners are typically non-dismissible until service stabilizes")

    url = str(cta_url or "").strip()
    lbl = str(cta_label or "").strip()
    if lbl and not url:
        errors.append("cta_label provided without cta_url")
    if url and not (url.lower().startswith("https://") or url.lower().startswith("http://")):
        errors.append(f"cta_url has unsafe scheme: {url!r}")
    if url and not lbl:
        warnings.append("cta_url provided without descriptive cta_label")

    meta = LEVEL_STYLES[lvl]
    return {
        "valid": len(errors) == 0,
        "level": lvl,
        "role": meta["role"],
        "aria_live": meta["aria_live"],
        "dismissible": eff_dismiss,
        "errors": errors,
        "warnings": warnings,
    }


def render_status_banner(
    title: str,
    level: str = "info",
    message: str = "",
    banner_id: str = "banner-1",
    dismissible: bool | None = None,
    cta_label: str = "",
    cta_url: str = "",
    theme: str = "auto",
) -> dict[str, Any]:
    """Compile a single notice spec into accessible zero-CDN HTML and CSS."""
    audit = audit_banner_spec(
        title=title, level=level, message=message, dismissible=dismissible, cta_label=cta_label, cta_url=cta_url
    )
    if not audit["valid"]:
        raise ValueError(f"Invalid banner spec: {'; '.join(audit['errors'])}")
    theme_key = str(theme or "auto").strip().lower()
    if theme_key not in {"auto", "light", "dark"}:
        raise ValueError(f"Unsupported theme: {theme!r}")

    lvl = audit["level"]
    st = LEVEL_STYLES[lvl]
    esc = html.escape
    if theme_key == "dark":
        bg, fg, bd = st["dark_bg"], st["dark_fg"], st["dark_border"]
    else:
        bg, fg, bd = st["light_bg"], st["light_fg"], st["light_border"]

    cta_html = ""
    if cta_url.strip():
        label_txt = cta_label.strip() or "Learn more"
        cta_html = (
            f" <a href='{esc(cta_url.strip())}' "
            f"style='color:inherit;font-weight:700;text-decoration:underline;'>{esc(label_txt)}</a>"
        )
    msg_html = f" <span>{esc(message.strip())}</span>" if message.strip() else ""
    dismiss_html = (
        f"<button type='button' aria-label='Dismiss {esc(title.strip())}' "
        f"style='margin-left:auto;background:transparent;border:1px solid currentColor;border-radius:4px;color:inherit;padding:2px 8px;cursor:pointer;'>Dismiss</button>"
        if audit["dismissible"]
        else ""
    )
    html_snippet = (
        f"<div id='{esc(banner_id)}' role='{st['role']}' aria-live='{st['aria_live']}' "
        f"data-banner-level='{lvl}' "
        f"style='display:flex;align-items:center;gap:10px;padding:10px 14px;border:1px solid {bd};"
        f"border-radius:8px;background:{bg};color:{fg};font-family:system-ui,sans-serif;font-size:14px;'>"
        f"<strong>[{lvl.upper()}] {esc(title.strip())}</strong>{msg_html}{cta_html}{dismiss_html}</div>"
    )
    return {
        "banner_id": banner_id,
        "level": lvl,
        "role": st["role"],
        "aria_live": st["aria_live"],
        "dismissible": audit["dismissible"],
        "zero_cdn": True,
        "html": html_snippet,
        "warnings": audit["warnings"],
    }


def render_banner_stack(
    banners: list[dict[str, Any]],
    max_visible: int = 2,
    theme: str = "auto",
) -> dict[str, Any]:
    """Order active banners by severity and render up to max_visible."""
    if not isinstance(banners, list):
        raise ValueError("banners must be a list")
    cap = int(max_visible)
    if cap < 1 or cap > 10:
        raise ValueError("max_visible must be between 1 and 10")

    ordered = sorted(
        banners,
        key=lambda b: -LEVEL_STYLES.get(str(b.get("level", "info")).strip().lower(), LEVEL_STYLES["info"])["rank"],
    )
    visible = ordered[:cap]
    hidden_count = max(0, len(ordered) - len(visible))

    rendered: list[str] = []
    for idx, b in enumerate(visible, start=1):
        out = render_status_banner(
            title=str(b.get("title", "")),
            level=str(b.get("level", "info")),
            message=str(b.get("message", "")),
            banner_id=str(b.get("banner_id", f"banner-{idx}")),
            dismissible=b.get("dismissible"),
            cta_label=str(b.get("cta_label", "")),
            cta_url=str(b.get("cta_url", "")),
            theme=theme,
        )
        rendered.append(out["html"])

    container = "<section aria-label='Active notices' style='display:flex;flex-direction:column;gap:8px;'>\n" + "\n".join(rendered) + "\n</section>"
    return {
        "total_banners": len(banners),
        "visible_count": len(visible),
        "hidden_count": hidden_count,
        "zero_cdn": True,
        "html": container,
    }


TOOL_HANDLERS = {
    "render_status_banner": render_status_banner,
    "audit_banner_spec": audit_banner_spec,
    "render_banner_stack": render_banner_stack,
    "build_banner_theme_css": build_banner_theme_css,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="In-App Banner & Outage Notice HTML Kit CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
