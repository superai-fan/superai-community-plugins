"""Universal app-link landing card, inline SVG QR matrix, and manifest generator (pure stdlib)."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-deep-qr"

_RESERVED_SCHEMES = frozenset({"http", "https", "javascript", "data", "file", "vbscript"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_landing_card_html",
        "description": "Compile a zero-CDN, zero-JS HTML app-link landing card with SVG matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "universal_url": {"type": "string"},
                "tagline": {"type": "string"},
                "ios_store_url": {"type": "string"},
                "android_store_url": {"type": "string"},
                "web_fallback_url": {"type": "string"},
                "custom_scheme": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["app_name", "universal_url"],
        },
    },
    {
        "name": "generate_deeplink_matrix_svg",
        "description": "Render a deterministic inline SVG matrix preview for a deep-link URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "size_px": {"type": "integer"},
                "caption": {"type": "string"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "audit_app_link_spec",
        "description": "Audit universal link HTTPS enforcement, fallbacks, and scheme hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "universal_url": {"type": "string"},
                "ios_store_url": {"type": "string"},
                "android_store_url": {"type": "string"},
                "web_fallback_url": {"type": "string"},
                "custom_scheme": {"type": "string"},
            },
            "required": ["universal_url"],
        },
    },
    {
        "name": "build_association_manifests",
        "description": "Generate iOS AASA and Android assetlinks.json skeleton manifests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ios_team_id": {"type": "string"},
                "ios_bundle_id": {"type": "string"},
                "android_package": {"type": "string"},
                "android_sha256_fingerprints": {"type": "array", "items": {"type": "string"}},
                "paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ios_team_id", "ios_bundle_id", "android_package"],
        },
    },
]


def _parse_url(raw: str) -> tuple[str, str]:
    text = str(raw or "").strip()
    if "://" not in text:
        return "", ""
    scheme, rest = text.split("://", 1)
    authority = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    host = authority.rsplit("@", 1)[-1].split(":", 1)[0]
    return scheme.lower(), host.lower()


def _matrix_svg_markup(url: str, size_px: int = 168, fg: str = "#0f172a", bg: str = "#ffffff") -> str:
    n = 21
    cell = size_px / n
    grid = [[False] * n for _ in range(n)]

    def _finder(r0: int, c0: int) -> None:
        for r in range(7):
            for c in range(7):
                grid[r0 + r][c0 + c] = r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4)

    _finder(0, 0)
    _finder(0, n - 7)
    _finder(n - 7, 0)

    raw_bytes = hashlib.sha256(url.encode("utf-8")).digest() + hashlib.sha512(url.encode("utf-8")).digest()
    bits = [bool((b >> shift) & 1) for b in raw_bytes for shift in range(7, -1, -1)]
    bi = 0
    for r in range(n):
        for c in range(n):
            if (r < 8 and c < 8) or (r < 8 and c >= n - 8) or (r >= n - 8 and c < 8):
                continue
            grid[r][c] = bits[bi % len(bits)]
            bi += 1

    rects = [
        f'<rect x="{c * cell:.2f}" y="{r * cell:.2f}" width="{cell + 0.15:.2f}" height="{cell + 0.15:.2f}" fill="{fg}"/>'
        for r in range(n)
        for c in range(n)
        if grid[r][c]
    ]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size_px}" height="{size_px}" '
        f'viewBox="0 0 {size_px} {size_px}" role="img" aria-label="App link QR preview">'
        f'<rect width="{size_px}" height="{size_px}" fill="{bg}"/>'
        + "".join(rects)
        + "</svg>"
    )


def generate_deeplink_matrix_svg(url: str, size_px: int = 168, caption: str = "") -> dict[str, Any]:
    """Render a deterministic standalone SVG QR preview for a URL."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    if isinstance(size_px, bool) or not isinstance(size_px, int) or size_px < 84 or size_px > 512:
        raise ValueError("size_px must be an integer between 84 and 512")
    svg = _matrix_svg_markup(url.strip(), size_px=size_px)
    return {
        "plugin_id": PLUGIN_ID,
        "url": url.strip(),
        "size_px": size_px,
        "caption": caption,
        "svg": svg,
    }


def audit_app_link_spec(
    universal_url: str,
    ios_store_url: str = "",
    android_store_url: str = "",
    web_fallback_url: str = "",
    custom_scheme: str = "",
) -> dict[str, Any]:
    """Validate universal app-link HTTPS rules, fallbacks, and custom schemes."""
    findings: list[dict[str, str]] = []
    u_scheme, u_host = _parse_url(universal_url)
    if not u_scheme or not u_host:
        findings.append({"code": "DLQ-001", "severity": "critical", "message": "universal_url is invalid."})
    elif u_scheme != "https":
        findings.append({"code": "DLQ-002", "severity": "critical", "message": "universal_url must use https."})

    for label, raw in (("ios_store_url", ios_store_url), ("android_store_url", android_store_url), ("web_fallback_url", web_fallback_url)):
        if not str(raw or "").strip():
            findings.append({"code": "DLQ-003", "severity": "warning", "message": f"Missing {label} fallback."})
        else:
            s, h = _parse_url(raw)
            if s != "https" or not h:
                findings.append({"code": "DLQ-004", "severity": "high", "message": f"{label} must be a valid https URL."})

    if custom_scheme:
        cs = custom_scheme.strip().rstrip(":").lower()
        if cs in _RESERVED_SCHEMES:
            findings.append({"code": "DLQ-005", "severity": "critical", "message": f"custom_scheme '{cs}' is reserved or unsafe."})
        elif not re.match(r"^[a-z][a-z0-9+.\-]{2,31}$", cs):
            findings.append({"code": "DLQ-006", "severity": "high", "message": f"custom_scheme '{cs}' format is invalid."})

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def build_landing_card_html(
    app_name: str,
    universal_url: str,
    tagline: str = "Scan to open on mobile or choose a platform below.",
    ios_store_url: str = "",
    android_store_url: str = "",
    web_fallback_url: str = "",
    custom_scheme: str = "",
    theme: str = "light",
) -> dict[str, Any]:
    """Generate a zero-CDN, zero-JS HTML landing card with OS fallback links."""
    if not app_name or not str(app_name).strip():
        raise ValueError("app_name must be non-empty")
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'")

    audit = audit_app_link_spec(
        universal_url=universal_url,
        ios_store_url=ios_store_url,
        android_store_url=android_store_url,
        web_fallback_url=web_fallback_url,
        custom_scheme=custom_scheme,
    )
    svg = _matrix_svg_markup(universal_url.strip(), size_px=168)
    page_bg = "#0f172a" if theme == "dark" else "#f1f5f9"
    card_bg = "#1e293b" if theme == "dark" else "#ffffff"
    ink = "#f8fafc" if theme == "dark" else "#0f172a"
    muted = "#cbd5e1" if theme == "dark" else "#475569"

    buttons: list[str] = []
    for label, href in (("Open in iOS", ios_store_url), ("Open in Android", android_store_url), ("Continue on Web", web_fallback_url or universal_url)):
        s, h = _parse_url(href)
        if s == "https" and h:
            buttons.append(f'<a class="btn" href="{html.escape(href, quote=True)}">{html.escape(label)}</a>')

    scheme_meta = (
        f'<p class="scheme">Custom scheme: <code>{html.escape(custom_scheme.strip())}</code></p>'
        if custom_scheme.strip() else ""
    )
    doc = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(app_name)}</title>"
        "<style>"
        f"body{{margin:0;min-height:100vh;display:grid;place-items:center;background:{page_bg};color:{ink};font-family:system-ui,sans-serif;padding:16px}}"
        f".card{{max-width:400px;width:100%;background:{card_bg};border-radius:16px;padding:24px;text-align:center;box-shadow:0 10px 30px rgba(0,0,0,0.12)}}"
        f"p{{color:{muted};font-size:14px;line-height:1.5}}.qr{{margin:16px auto;display:inline-block;padding:12px;background:#fff;border-radius:12px}}"
        ".links{display:flex;flex-direction:column;gap:10px;margin-top:16px}"
        ".btn{display:block;padding:12px 16px;border-radius:10px;background:#2563eb;color:#fff;text-decoration:none;font-weight:600}"
        ".scheme{font-size:12px;margin-top:12px}"
        "</style></head><body><main class=\"card\">"
        f"<h1>{html.escape(app_name)}</h1>"
        f"<p>{html.escape(tagline)}</p>"
        f'<div class="qr">{svg}</div>'
        f'<div class="links">{"".join(buttons)}</div>'
        f"{scheme_meta}</main></body></html>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "theme": theme,
        "audit_status": audit["status"],
        "button_count": len(buttons),
        "html": doc,
    }


def build_association_manifests(
    ios_team_id: str,
    ios_bundle_id: str,
    android_package: str,
    android_sha256_fingerprints: list[str] | None = None,
    paths: list[str] | None = None,
) -> dict[str, Any]:
    """Generate iOS apple-app-site-association and Android assetlinks skeletons."""
    team = str(ios_team_id or "").strip()
    bundle = str(ios_bundle_id or "").strip()
    pkg = str(android_package or "").strip()
    if not team or not bundle or not pkg:
        raise ValueError("ios_team_id, ios_bundle_id, and android_package are required")
    route_paths = [str(p).strip() for p in (paths or ["/open/*", "/invite/*"]) if str(p).strip()]
    fps = [str(f).strip().upper() for f in (android_sha256_fingerprints or ["AA:BB:CC:DD:PLACEHOLDER"]) if str(f).strip()]

    aasa = {
        "applinks": {
            "details": [
                {
                    "appIDs": [f"{team}.{bundle}"],
                    "components": [{"/": p} for p in route_paths],
                }
            ]
        }
    }
    assetlinks = [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": pkg,
                "sha256_cert_fingerprints": fps,
            },
        }
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "apple_app_site_association": aasa,
        "assetlinks_json": assetlinks,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-deep-qr."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "build_landing_card_html":
        return build_landing_card_html(**args)
    if name == "generate_deeplink_matrix_svg":
        return generate_deeplink_matrix_svg(**args)
    if name == "audit_app_link_spec":
        return audit_app_link_spec(**args)
    if name == "build_association_manifests":
        return build_association_manifests(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Universal app-link QR landing card generator.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
