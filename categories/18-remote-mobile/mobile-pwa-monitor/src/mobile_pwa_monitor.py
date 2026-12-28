#!/usr/bin/env python3
"""Offline mobile PWA manifest builder, SW cache-policy blueprint, alert checker, and HTML cards.

Pure Python 3.12 stdlib. 100% self-contained output with zero external CDNs or network calls.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-pwa-monitor"

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_ICON_SIZE_RE = re.compile(r"^\d+x\d+$")
_ALLOWED_DISPLAY = frozenset({"standalone", "fullscreen", "minimal-ui", "browser"})
_ALLOWED_STRATEGIES = frozenset({"cache-first", "network-first", "stale-while-revalidate"})
_ALLOWED_OPS = frozenset({"gt", "gte", "lt", "lte", "eq"})


def _is_safe_relative_path(path: str) -> bool:
    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
        return False
    lowered = path.lower()
    if "://" in lowered or ".." in path.split("/"):
        return False
    return True


def build_pwa_manifest(
    name: str,
    short_name: str,
    start_url: str = "/",
    display: str = "standalone",
    theme_color: str = "#0f172a",
    background_color: str = "#0f172a",
    icons: list[dict[str, Any]] | None = None,
    orientation: str = "portrait-primary",
    lang: str = "en",
) -> dict[str, Any]:
    if not isinstance(name, str) or not (1 <= len(name.strip()) <= 80):
        raise ValueError("name must be 1..80 characters")
    if not isinstance(short_name, str) or not (1 <= len(short_name.strip()) <= 24):
        raise ValueError("short_name must be 1..24 characters")
    if not _is_safe_relative_path(start_url):
        raise ValueError("start_url must be a safe relative path starting with '/'")
    if display not in _ALLOWED_DISPLAY:
        raise ValueError(f"display must be one of {sorted(_ALLOWED_DISPLAY)}")
    for field_name, color in (("theme_color", theme_color), ("background_color", background_color)):
        if not isinstance(color, str) or not _HEX_COLOR_RE.match(color):
            raise ValueError(f"{field_name} must be a 6-digit hex color like #0f172a")

    clean_icons: list[dict[str, str]] = []
    warnings: list[str] = []
    for item in icons or []:
        src = str(item.get("src", ""))
        sizes = str(item.get("sizes", ""))
        mime = str(item.get("type", "image/png"))
        if not _is_safe_relative_path(src):
            raise ValueError(f"icon src must be a safe relative path: {src!r}")
        if not _ICON_SIZE_RE.match(sizes):
            raise ValueError(f"icon sizes must match WxH format: {sizes!r}")
        clean_icons.append({"src": src, "sizes": sizes, "type": mime})

    if not clean_icons:
        warnings.append("No icons provided; add 192x192 and 512x512 icons for install prompts.")

    manifest = {
        "name": name.strip(),
        "short_name": short_name.strip(),
        "start_url": start_url,
        "scope": "/",
        "display": display,
        "orientation": orientation,
        "lang": lang,
        "theme_color": theme_color.lower(),
        "background_color": background_color.lower(),
        "icons": clean_icons,
    }
    return {
        "manifest": manifest,
        "manifest_json": json.dumps(manifest, ensure_ascii=False, indent=2),
        "warnings": warnings,
    }


def build_sw_policy(
    cache_version: str = "v1",
    precache_assets: list[str] | None = None,
    routes: list[dict[str, Any]] | None = None,
    default_strategy: str = "network-first",
) -> dict[str, Any]:
    safe_ver = re.sub(r"[^a-zA-Z0-9._-]", "", str(cache_version))
    if not safe_ver:
        raise ValueError("cache_version must contain alphanumeric characters")
    if default_strategy not in _ALLOWED_STRATEGIES:
        raise ValueError(f"default_strategy must be one of {sorted(_ALLOWED_STRATEGIES)}")

    precache = list(precache_assets if precache_assets is not None else ["/", "/offline.html"])
    for asset in precache:
        if not _is_safe_relative_path(asset):
            raise ValueError(f"precache asset must be a safe relative path: {asset!r}")

    policy_routes: list[dict[str, Any]] = []
    for r in routes or []:
        prefix = str(r.get("prefix", ""))
        strategy = str(r.get("strategy", default_strategy))
        max_entries = int(r.get("max_entries", 50))
        if not _is_safe_relative_path(prefix):
            raise ValueError(f"route prefix must be a safe relative path: {prefix!r}")
        if strategy not in _ALLOWED_STRATEGIES:
            raise ValueError(f"invalid strategy {strategy!r}")
        if not (1 <= max_entries <= 500):
            raise ValueError("max_entries must be between 1 and 500")
        policy_routes.append({
            "prefix": prefix,
            "strategy": strategy,
            "max_entries": max_entries,
        })

    cache_name = f"pwa-monitor-{safe_ver}"
    precache_json = json.dumps(precache, ensure_ascii=False)
    routes_json = json.dumps(policy_routes, ensure_ascii=False)
    blueprint_lines = [
        f"// Static offline Service Worker blueprint ({cache_name})",
        f"const CACHE_NAME = {json.dumps(cache_name)};",
        f"const PRECACHE = {precache_json};",
        f"const ROUTES = {routes_json};",
        f"const DEFAULT_STRATEGY = {json.dumps(default_strategy)};",
        "self.addEventListener('install', (event) => {",
        "  event.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(PRECACHE)));",
        "});",
        "self.addEventListener('activate', (event) => {",
        "  event.waitUntil(caches.keys().then((keys) =>",
        "    Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))",
        "  ));",
        "});",
        "// Route strategy selector (attach your audited same-origin fetch handler in app build).",
        "function pickStrategy(pathname) {",
        "  const hit = ROUTES.find((r) => pathname.startsWith(r.prefix));",
        "  return hit ? hit.strategy : DEFAULT_STRATEGY;",
        "}",
    ]
    return {
        "cache_name": cache_name,
        "precache_assets": precache,
        "routes": policy_routes,
        "default_strategy": default_strategy,
        "blueprint_js": "\n".join(blueprint_lines) + "\n",
    }


def _check_op(value: float, op: str, threshold: float) -> bool:
    if op == "gt":
        return value > threshold
    if op == "gte":
        return value >= threshold
    if op == "lt":
        return value < threshold
    if op == "lte":
        return value <= threshold
    if op == "eq":
        return value == threshold
    raise ValueError(f"Unsupported operator: {op!r}")


def evaluate_metric_alerts(
    metrics: dict[str, Any],
    rules: list[dict[str, Any]],
) -> dict[str, Any]:
    if not isinstance(metrics, dict):
        raise ValueError("metrics must be an object")
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")

    results: list[dict[str, Any]] = []
    worst = "ok"
    rank = {"ok": 0, "warn": 1, "critical": 2, "missing": 1}

    for rule in rules:
        name = str(rule.get("metric", "")).strip()
        if not name:
            raise ValueError("each rule requires a non-empty 'metric' name")
        op = str(rule.get("op", "gt"))
        if op not in _ALLOWED_OPS:
            raise ValueError(f"rule op must be one of {sorted(_ALLOWED_OPS)}")
        warn_t = rule.get("warn")
        crit_t = rule.get("critical")
        if name not in metrics:
            state = "missing"
            detail = "metric not reported"
            val_out: float | None = None
        else:
            val = float(metrics[name])
            val_out = val
            if crit_t is not None and _check_op(val, op, float(crit_t)):
                state = "critical"
                detail = f"{val} {op} {crit_t} (delta={val - float(crit_t):+.2f})"
            elif warn_t is not None and _check_op(val, op, float(warn_t)):
                state = "warn"
                detail = f"{val} {op} {warn_t} (delta={val - float(warn_t):+.2f})"
            else:
                state = "ok"
                detail = "within threshold"

        if rank[state] > rank[worst]:
            worst = state
        results.append({
            "metric": name,
            "value": val_out,
            "status": state,
            "op": op,
            "warn": warn_t,
            "critical": crit_t,
            "detail": detail,
        })

    return {
        "overall_status": worst,
        "total_rules": len(results),
        "critical_count": sum(1 for r in results if r["status"] == "critical"),
        "warn_count": sum(1 for r in results if r["status"] == "warn"),
        "ok_count": sum(1 for r in results if r["status"] == "ok"),
        "checks": results,
    }


def _sparkline_svg(values: list[float], color: str) -> str:
    if not values:
        return ""
    nums = [float(v) for v in values[-24:]]
    lo, hi = min(nums), max(nums)
    span = (hi - lo) or 1.0
    w, h = 120, 28
    step = w / max(1, len(nums) - 1)
    pts = " ".join(
        f"{i * step:.1f},{h - 2 - ((v - lo) / span) * (h - 4):.1f}"
        for i, v in enumerate(nums)
    )
    return (
        f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true">'
        f'<polyline fill="none" stroke="{html.escape(color, quote=True)}" stroke-width="2" points="{pts}"/>'
        f"</svg>"
    )


def render_status_cards_html(
    title: str,
    cards: list[dict[str, Any]],
    updated_label: str = "offline snapshot",
) -> dict[str, Any]:
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if not isinstance(cards, list):
        raise ValueError("cards must be a list")

    color_map = {"ok": "#22c55e", "warn": "#f59e0b", "critical": "#ef4444"}
    rendered: list[str] = []
    for card in cards:
        label = html.escape(str(card.get("label", "Metric")))
        value = html.escape(str(card.get("value", "-")))
        unit = html.escape(str(card.get("unit", "")))
        status = str(card.get("status", "ok")).lower()
        if status not in color_map:
            status = "warn"
        spark = _sparkline_svg(card.get("history", []), color_map[status])
        rendered.append(
            f'<article class="card {status}"><div class="head"><span>{label}</span>'
            f'<span class="pill">{html.escape(status.upper())}</span></div>'
            f'<div class="metric">{value}<small>{unit}</small></div>{spark}</article>'
        )

    safe_title = html.escape(title.strip())
    safe_updated = html.escape(str(updated_label))
    doc = (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{safe_title}</title>"
        "<style>"
        ":root{--bg:#f8fafc;--card:#ffffff;--fg:#0f172a;--muted:#64748b;--border:#e2e8f0}"
        "@media(prefers-color-scheme:dark){:root{--bg:#0f172a;--card:#1e293b;--fg:#f1f5f9;--muted:#94a3b8;--border:#334155}}"
        "body{margin:0;background:var(--bg);color:var(--fg);font-family:system-ui,-apple-system,sans-serif;padding:16px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;max-width:720px;margin:0 auto}"
        "header{max-width:720px;margin:0 auto 14px;display:flex;justify-content:space-between;align-items:baseline}"
        "h1{font-size:1.2rem;margin:0}.muted{color:var(--muted);font-size:.8rem}"
        ".card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:12px}"
        ".head{display:flex;justify-content:space-between;font-size:.85rem;color:var(--muted)}"
        ".metric{font-size:1.5rem;font-weight:700;margin:6px 0}.metric small{font-size:.8rem;margin-left:3px;color:var(--muted)}"
        ".pill{font-size:.7rem;font-weight:700;padding:2px 6px;border-radius:999px}"
        ".ok .pill{background:#dcfce7;color:#166534}.warn .pill{background:#fef3c7;color:#92400e}.critical .pill{background:#fee2e2;color:#991b1b}"
        "</style></head><body>"
        f"<header><h1>{safe_title}</h1><span class=\"muted\">{safe_updated}</span></header>"
        f"<main class=\"grid\">{''.join(rendered)}</main>"
        "</body></html>"
    )
    return {
        "html": doc,
        "card_count": len(cards),
        "external_assets": 0,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_pwa_manifest",
        "description": "Validate and build a mobile Web App Manifest JSON with safe relative paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "short_name": {"type": "string"},
                "start_url": {"type": "string", "default": "/"},
                "display": {"type": "string", "default": "standalone"},
                "theme_color": {"type": "string", "default": "#0f172a"},
                "background_color": {"type": "string", "default": "#0f172a"},
                "icons": {"type": "array", "items": {"type": "object"}},
                "orientation": {"type": "string", "default": "portrait-primary"},
                "lang": {"type": "string", "default": "en"},
            },
            "required": ["name", "short_name"],
        },
    },
    {
        "name": "build_sw_policy",
        "description": "Generate an offline service-worker cache policy JSON and safe static JS blueprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cache_version": {"type": "string", "default": "v1"},
                "precache_assets": {"type": "array", "items": {"type": "string"}},
                "routes": {"type": "array", "items": {"type": "object"}},
                "default_strategy": {"type": "string", "default": "network-first"},
            },
        },
    },
    {
        "name": "evaluate_metric_alerts",
        "description": "Evaluate numeric metrics against warning and critical threshold rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "object"},
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["metrics", "rules"],
        },
    },
    {
        "name": "render_status_cards_html",
        "description": "Render self-contained responsive HTML status cards with inline SVG sparklines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "cards": {"type": "array", "items": {"type": "object"}},
                "updated_label": {"type": "string", "default": "offline snapshot"},
            },
            "required": ["title", "cards"],
        },
    },
]


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_pwa_manifest":
            return {
                "ok": True,
                "result": build_pwa_manifest(
                    name=args["name"],
                    short_name=args["short_name"],
                    start_url=args.get("start_url", "/"),
                    display=args.get("display", "standalone"),
                    theme_color=args.get("theme_color", "#0f172a"),
                    background_color=args.get("background_color", "#0f172a"),
                    icons=args.get("icons"),
                    orientation=args.get("orientation", "portrait-primary"),
                    lang=args.get("lang", "en"),
                ),
            }
        if tool_name == "build_sw_policy":
            return {
                "ok": True,
                "result": build_sw_policy(
                    cache_version=args.get("cache_version", "v1"),
                    precache_assets=args.get("precache_assets"),
                    routes=args.get("routes"),
                    default_strategy=args.get("default_strategy", "network-first"),
                ),
            }
        if tool_name == "evaluate_metric_alerts":
            return {
                "ok": True,
                "result": evaluate_metric_alerts(args["metrics"], args["rules"]),
            }
        if tool_name == "render_status_cards_html":
            return {
                "ok": True,
                "result": render_status_cards_html(
                    title=args["title"],
                    cards=args["cards"],
                    updated_label=args.get("updated_label", "offline snapshot"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{PLUGIN_ID} CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
