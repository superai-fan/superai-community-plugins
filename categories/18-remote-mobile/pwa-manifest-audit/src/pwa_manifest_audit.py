"""PWA Web Manifest & Offline Readiness Auditor - stdlib only.

Validates manifest.webmanifest fields, icon size/purpose matrices, start_url
and scope consistency, installability scores, and generates minimal Service
Worker cache plan JSON with offline fallback defaults.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pwa-manifest-audit"

VALID_DISPLAY = ("fullscreen", "standalone", "minimal-ui", "browser")
VALID_ORIENTATIONS = (
    "any",
    "natural",
    "landscape",
    "landscape-primary",
    "landscape-secondary",
    "portrait",
    "portrait-primary",
    "portrait-secondary",
)
VALID_PURPOSES = ("any", "maskable", "monochrome")
REQUIRED_ICON_SIZES = (192, 512)
DEFAULT_BASE_ORIGIN = "https://app.example.com"

_HEX_COLOR_PATTERN = r"^#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$"
_SIZE_TOKEN_PATTERN = r"^(\d{2,4})x(\d{2,4})$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_pwa_manifest",
        "description": "Audit a PWA manifest.webmanifest object and compute an installability score (0-100), grade, and prioritized findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object", "description": "Parsed manifest.webmanifest JSON dictionary."},
                "base_url": {"type": "string", "description": "Origin URL used to resolve relative paths (default https://app.example.com)."},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "analyze_icon_matrix",
        "description": "Audit PWA manifest icon declarations for 192x192/512x512 coverage, maskable purpose hygiene, MIME types, and duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "array", "description": "List of manifest icon objects."},
            },
            "required": ["icons"],
        },
    },
    {
        "name": "check_scope_alignment",
        "description": "Verify start_url, scope, id, and shortcut URLs share the same origin and fall within the manifest scope.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object", "description": "Parsed manifest.webmanifest JSON dictionary."},
                "base_url": {"type": "string", "description": "Origin URL used to resolve relative paths (default https://app.example.com)."},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "generate_sw_cache_plan",
        "description": "Generate a minimal, ready-to-paste Service Worker cache plan JSON covering app shell precaching and runtime strategies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object", "description": "Parsed manifest.webmanifest JSON dictionary."},
                "cache_version": {"type": "string", "description": "Cache namespace version tag (default v1)."},
                "offline_fallback": {"type": "string", "description": "Offline fallback HTML path (default /offline.html)."},
                "static_assets": {"type": "array", "items": {"type": "string"}, "description": "Additional app-shell asset paths to precache."},
                "api_prefixes": {"type": "array", "items": {"type": "string"}, "description": "API path prefixes using network-first strategy."},
                "max_runtime_entries": {"type": "integer", "description": "Maximum cached runtime entries (default 80)."},
            },
            "required": ["manifest"],
        },
    },
]


def _is_valid_color(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    if re.match(_HEX_COLOR_PATTERN, text):
        return True
    return text.lower() in {"white", "black", "transparent"}


def _parse_icon_sizes(sizes_val: Any) -> tuple[list[tuple[int, int]], bool, list[str]]:
    if not isinstance(sizes_val, str) or not sizes_val.strip():
        return [], False, ["missing sizes declaration"]
    parsed: list[tuple[int, int]] = []
    has_any = False
    errors: list[str] = []
    for token in sizes_val.strip().split():
        if token.lower() == "any":
            has_any = True
            continue
        m = re.match(_SIZE_TOKEN_PATTERN, token)
        if not m:
            errors.append(f"invalid size token '{token}'")
            continue
        parsed.append((int(m.group(1)), int(m.group(2))))
    return parsed, has_any, errors


def analyze_icon_matrix(icons: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze PWA icon entries for coverage, purpose separation, and duplicates."""
    if not isinstance(icons, list):
        return {
            "valid": False,
            "icon_count": 0,
            "coverage": {},
            "findings": [{"rule_id": "PWA-ICO-000", "severity": "HIGH", "message": "icons must be a list."}],
        }

    findings: list[dict[str, str]] = []
    matrix: list[dict[str, Any]] = []
    seen_slots: set[tuple[str, str, str]] = set()
    covered_any: set[int] = set()
    covered_maskable: set[int] = set()
    has_svg = False

    if not icons:
        findings.append(
            {
                "rule_id": "PWA-ICO-001",
                "severity": "HIGH",
                "message": "Manifest contains no icons; browsers will not prompt installation.",
            }
        )

    for idx, icon in enumerate(icons):
        if not isinstance(icon, dict):
            findings.append({"rule_id": "PWA-ICO-002", "severity": "HIGH", "message": f"icons[{idx}] must be an object."})
            continue
        src = str(icon.get("src") or "").strip()
        mime = str(icon.get("type") or "").strip().lower()
        purpose_raw = str(icon.get("purpose") or "any").strip().lower()
        purposes = [p for p in purpose_raw.split() if p]
        dims, size_any, size_errors = _parse_icon_sizes(icon.get("sizes"))

        if not src:
            findings.append({"rule_id": "PWA-ICO-003", "severity": "HIGH", "message": f"icons[{idx}] is missing src."})
        elif src.startswith("http://"):
            findings.append({"rule_id": "PWA-ICO-004", "severity": "HIGH", "message": f"Icon '{src}' uses insecure HTTP URL."})

        if not mime:
            findings.append({"rule_id": "PWA-ICO-005", "severity": "LOW", "message": f"Icon '{src}' omits explicit MIME type."})
        elif mime == "image/svg+xml":
            has_svg = True

        for err in size_errors:
            findings.append({"rule_id": "PWA-ICO-006", "severity": "MEDIUM", "message": f"Icon '{src}': {err}."})

        invalid_purposes = [p for p in purposes if p not in VALID_PURPOSES]
        if invalid_purposes:
            findings.append(
                {
                    "rule_id": "PWA-ICO-007",
                    "severity": "MEDIUM",
                    "message": f"Icon '{src}' has unsupported purpose(s): {', '.join(invalid_purposes)}.",
                }
            )
        if "any" in purposes and "maskable" in purposes:
            findings.append(
                {
                    "rule_id": "PWA-ICO-008",
                    "severity": "MEDIUM",
                    "message": f"Icon '{src}' combines 'any maskable'; split into separate icons for clean safe-zone cropping.",
                }
            )

        for w, h in dims:
            if w != h:
                findings.append(
                    {
                        "rule_id": "PWA-ICO-009",
                        "severity": "LOW",
                        "message": f"Icon '{src}' is non-square ({w}x{h}); square icons avoid distortion.",
                    }
                )
            for purp in purposes:
                slot = (src, f"{w}x{h}", purp)
                if slot in seen_slots:
                    findings.append(
                        {
                            "rule_id": "PWA-ICO-010",
                            "severity": "LOW",
                            "message": f"Duplicate icon declaration for '{src}' ({w}x{h}, {purp}).",
                        }
                    )
                seen_slots.add(slot)
                if purp == "any" and w == h:
                    covered_any.add(w)
                if purp == "maskable" and w == h:
                    covered_maskable.add(w)

        if size_any and mime == "image/svg+xml":
            if "any" in purposes:
                covered_any.update(REQUIRED_ICON_SIZES)

        matrix.append(
            {
                "src": src,
                "type": mime,
                "sizes": icon.get("sizes", ""),
                "purposes": purposes,
                "parsed_dimensions": [f"{w}x{h}" for w, h in dims],
            }
        )

    missing_any = [s for s in REQUIRED_ICON_SIZES if s not in covered_any]
    missing_maskable = [s for s in REQUIRED_ICON_SIZES if s not in covered_maskable]
    for sz in missing_any:
        findings.append(
            {
                "rule_id": "PWA-ICO-011",
                "severity": "HIGH",
                "message": f"Missing required {sz}x{sz} icon with purpose 'any'.",
            }
        )
    if missing_maskable:
        findings.append(
            {
                "rule_id": "PWA-ICO-012",
                "severity": "MEDIUM",
                "message": f"Missing recommended maskable icon size(s): {', '.join(f'{s}x{s}' for s in missing_maskable)}.",
            }
        )

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "valid": high_count == 0,
        "icon_count": len(icons),
        "has_svg": has_svg,
        "coverage": {
            "any_sizes": sorted(covered_any),
            "maskable_sizes": sorted(covered_maskable),
            "missing_required_any": missing_any,
            "missing_recommended_maskable": missing_maskable,
        },
        "matrix": matrix,
        "findings": findings,
    }


def _split_url(url_text: str) -> tuple[str, str, str]:
    text = url_text.strip()
    if "://" in text:
        scheme, rest = text.split("://", 1)
        if "/" in rest:
            netloc, path_part = rest.split("/", 1)
            path = "/" + path_part
        else:
            netloc, path = rest, "/"
        path = path.split("#", 1)[0].split("?", 1)[0] or "/"
        return scheme.lower(), netloc.lower(), path
    path = text.split("#", 1)[0].split("?", 1)[0] or "/"
    return "", "", path


def _normalize_url_path(path: str) -> str:
    trailing = path.endswith("/") and path != "/"
    segs: list[str] = []
    for part in path.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if segs:
                segs.pop()
            continue
        segs.append(part)
    out = "/" + "/".join(segs)
    if trailing and not out.endswith("/"):
        out += "/"
    return out


def _resolve_url(value: str, base_url: str) -> tuple[str, str, str]:
    b_scheme, b_netloc, b_path = _split_url(base_url)
    v_scheme, v_netloc, v_path = _split_url(value)
    if v_scheme and v_netloc:
        norm_p = _normalize_url_path(v_path)
        origin = f"{v_scheme}://{v_netloc}"
        return f"{origin}{norm_p}", origin, norm_p
    if v_path.startswith("/"):
        norm_p = _normalize_url_path(v_path)
    else:
        base_dir = b_path.rsplit("/", 1)[0] + "/"
        norm_p = _normalize_url_path(base_dir + v_path)
    origin = f"{b_scheme}://{b_netloc}"
    return f"{origin}{norm_p}", origin, norm_p


def check_scope_alignment(
    manifest: dict[str, Any],
    base_url: str = DEFAULT_BASE_ORIGIN,
) -> dict[str, Any]:
    """Check origin and scope containment across start_url, scope, id, and shortcuts."""
    if not isinstance(manifest, dict):
        return {"aligned": False, "findings": [{"rule_id": "PWA-SCP-000", "severity": "HIGH", "message": "manifest must be an object."}]}

    base = str(base_url or DEFAULT_BASE_ORIGIN).strip()
    if not base.endswith("/"):
        base += "/"
    _, base_origin, _ = _resolve_url("/", base)

    start_raw = str(manifest.get("start_url") or "/").strip()
    scope_raw = str(manifest.get("scope") or "").strip()
    app_id_raw = str(manifest.get("id") or "").strip()

    start_full, start_origin, start_path = _resolve_url(start_raw, base)
    if scope_raw:
        scope_full, scope_origin, scope_path = _resolve_url(scope_raw, base)
    else:
        default_dir = start_path.rsplit("/", 1)[0] + "/"
        scope_full, scope_origin, scope_path = _resolve_url(default_dir, base)

    findings: list[dict[str, str]] = []
    if start_origin != base_origin:
        findings.append(
            {"rule_id": "PWA-SCP-001", "severity": "HIGH", "message": f"start_url '{start_raw}' is cross-origin relative to {base_origin}."}
        )
    if scope_origin != base_origin:
        findings.append(
            {"rule_id": "PWA-SCP-002", "severity": "HIGH", "message": f"scope '{scope_raw}' is cross-origin relative to {base_origin}."}
        )
    if not start_path.startswith(scope_path):
        findings.append(
            {"rule_id": "PWA-SCP-003", "severity": "HIGH", "message": f"start_url path '{start_path}' is outside scope path '{scope_path}'."}
        )

    if app_id_raw:
        _, id_origin, _ = _resolve_url(app_id_raw, base)
        if id_origin != base_origin:
            findings.append(
                {"rule_id": "PWA-SCP-004", "severity": "HIGH", "message": f"manifest id '{app_id_raw}' is cross-origin."}
            )
    else:
        findings.append(
            {"rule_id": "PWA-SCP-005", "severity": "LOW", "message": "manifest omits explicit 'id'; adding one stabilizes install identity across start_url edits."}
        )

    shortcuts_checked = 0
    raw_shortcuts = manifest.get("shortcuts", [])
    if isinstance(raw_shortcuts, list):
        for idx, sc in enumerate(raw_shortcuts):
            if not isinstance(sc, dict):
                continue
            sc_url = str(sc.get("url") or "").strip()
            if not sc_url:
                findings.append({"rule_id": "PWA-SCP-006", "severity": "MEDIUM", "message": f"shortcuts[{idx}] is missing url."})
                continue
            shortcuts_checked += 1
            _, sc_origin, sc_path = _resolve_url(sc_url, base)
            if sc_origin != base_origin or not sc_path.startswith(scope_path):
                findings.append(
                    {
                        "rule_id": "PWA-SCP-007",
                        "severity": "MEDIUM",
                        "message": f"Shortcut url '{sc_url}' escapes scope '{scope_path}'.",
                    }
                )

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "aligned": high_count == 0,
        "resolved": {
            "base_origin": base_origin,
            "start_url": start_full,
            "scope": scope_full,
            "scope_path": scope_path,
            "start_path": start_path,
            "shortcuts_checked": shortcuts_checked,
        },
        "findings": findings,
    }


def _score_to_grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 55:
        return "D"
    return "F"


def audit_pwa_manifest(
    manifest: dict[str, Any],
    base_url: str = DEFAULT_BASE_ORIGIN,
) -> dict[str, Any]:
    """Validate PWA manifest fields, icons, and scope to compute an installability score."""
    if not isinstance(manifest, dict):
        return {
            "installable": False,
            "score": 0,
            "grade": "F",
            "findings": [{"rule_id": "PWA-MAN-000", "severity": "HIGH", "message": "manifest must be a JSON object."}],
        }

    findings: list[dict[str, str]] = []
    score = 100

    def _penalize(rule_id: str, severity: str, points: int, message: str) -> None:
        nonlocal score
        score = max(0, score - points)
        findings.append({"rule_id": rule_id, "severity": severity, "message": message})

    name = str(manifest.get("name") or "").strip()
    short_name = str(manifest.get("short_name") or "").strip()
    if not name and not short_name:
        _penalize("PWA-MAN-001", "HIGH", 25, "Missing both 'name' and 'short_name'.")
    elif not name:
        _penalize("PWA-MAN-002", "MEDIUM", 8, "Missing 'name'; using short_name alone limits desktop install prompts.")
    if not short_name:
        _penalize("PWA-MAN-003", "MEDIUM", 6, "Missing 'short_name' recommended for home-screen labels.")
    elif len(short_name) > 12:
        _penalize("PWA-MAN-004", "LOW", 3, f"short_name '{short_name}' ({len(short_name)} chars) may truncate on narrow mobile launchers.")

    display = str(manifest.get("display") or "").strip().lower()
    if display not in VALID_DISPLAY:
        _penalize("PWA-MAN-005", "HIGH", 15, f"Invalid or missing display mode '{display}'.")
    elif display == "browser":
        _penalize("PWA-MAN-006", "MEDIUM", 10, "display='browser' prevents standalone installability.")

    if not manifest.get("start_url"):
        _penalize("PWA-MAN-007", "HIGH", 12, "Missing 'start_url'.")

    if not manifest.get("theme_color"):
        _penalize("PWA-MAN-008", "LOW", 4, "Missing 'theme_color' for mobile browser chrome tinting.")
    elif not _is_valid_color(manifest.get("theme_color")):
        _penalize("PWA-MAN-009", "MEDIUM", 5, f"Invalid theme_color '{manifest.get('theme_color')}'.")

    if not manifest.get("background_color"):
        _penalize("PWA-MAN-010", "LOW", 4, "Missing 'background_color' for splash screen rendering.")
    elif not _is_valid_color(manifest.get("background_color")):
        _penalize("PWA-MAN-011", "MEDIUM", 5, f"Invalid background_color '{manifest.get('background_color')}'.")

    orientation = str(manifest.get("orientation") or "").strip().lower()
    if orientation and orientation not in VALID_ORIENTATIONS:
        _penalize("PWA-MAN-012", "LOW", 3, f"Unsupported orientation '{orientation}'.")

    if not manifest.get("description"):
        _penalize("PWA-MAN-013", "LOW", 2, "Missing 'description' improves install sheet clarity.")
    if not manifest.get("lang"):
        _penalize("PWA-MAN-014", "LOW", 2, "Missing 'lang' attribute for accessibility metadata.")

    icon_report = analyze_icon_matrix(manifest.get("icons", []))
    for f in icon_report["findings"]:
        pts = 15 if f["severity"] == "HIGH" else (4 if f["severity"] == "MEDIUM" else 1)
        _penalize(f["rule_id"], f["severity"], pts, f["message"])

    scope_report = check_scope_alignment(manifest, base_url=base_url)
    for f in scope_report["findings"]:
        pts = 15 if f["severity"] == "HIGH" else (4 if f["severity"] == "MEDIUM" else 1)
        _penalize(f["rule_id"], f["severity"], pts, f["message"])

    installable = (
        bool(name or short_name)
        and display in ("standalone", "fullscreen", "minimal-ui")
        and bool(manifest.get("start_url"))
        and icon_report["valid"]
        and scope_report["aligned"]
    )
    return {
        "installable": installable,
        "score": score,
        "grade": _score_to_grade(score),
        "summary": {
            "name": name,
            "short_name": short_name,
            "display": display,
            "icon_count": icon_report["icon_count"],
            "finding_count": len(findings),
            "high_count": sum(1 for f in findings if f["severity"] == "HIGH"),
        },
        "icon_report": icon_report["coverage"],
        "scope_report": scope_report["resolved"],
        "findings": findings,
    }


def generate_sw_cache_plan(
    manifest: dict[str, Any],
    cache_version: str = "v1",
    offline_fallback: str = "/offline.html",
    static_assets: list[str] | None = None,
    api_prefixes: list[str] | None = None,
    max_runtime_entries: int = 80,
) -> dict[str, Any]:
    """Generate a minimal Service Worker cache plan JSON from a manifest."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be a JSON object")

    slug = re.sub(r"[^a-z0-9-]+", "-", str(manifest.get("short_name") or manifest.get("name") or "app").lower()).strip("-") or "app"
    ver = re.sub(r"[^A-Za-z0-9._-]+", "-", str(cache_version or "v1")).strip("-") or "v1"
    start_url = str(manifest.get("start_url") or "/").strip()
    scope = str(manifest.get("scope") or "/").strip()
    fallback = str(offline_fallback or "/offline.html").strip()

    precache: list[str] = [start_url, fallback, "/manifest.webmanifest"]
    raw_icons = manifest.get("icons", [])
    if isinstance(raw_icons, list):
        for icon in raw_icons:
            if isinstance(icon, dict) and icon.get("src"):
                src = str(icon["src"]).strip()
                if src not in precache and not src.startswith("http://"):
                    precache.append(src)
    for asset in static_assets or []:
        s = str(asset).strip()
        if s and s not in precache:
            precache.append(s)

    max_entries = max(10, min(500, int(max_runtime_entries)))
    routes: list[dict[str, Any]] = [
        {
            "match": "document_navigation",
            "strategy": "network-first",
            "timeout_ms": 3500,
            "fallback": fallback,
            "cache_name": f"{slug}-pages-{ver}",
        },
        {
            "match": "static_shell_assets",
            "extensions": [".js", ".css", ".woff2", ".svg", ".png"],
            "strategy": "stale-while-revalidate",
            "max_entries": max_entries,
            "max_age_seconds": 86400 * 7,
            "cache_name": f"{slug}-assets-{ver}",
        },
    ]
    for prefix in api_prefixes or ["/api/"]:
        p = str(prefix).strip()
        if p:
            routes.append(
                {
                    "match": f"prefix:{p}",
                    "strategy": "network-first",
                    "timeout_ms": 4000,
                    "cache_name": f"{slug}-api-{ver}",
                    "cache_statuses": [200],
                }
            )

    return {
        "schema_version": "1.0",
        "cache_prefix": f"{slug}-{ver}",
        "scope": scope,
        "cleanup_old_caches": True,
        "skip_waiting": False,
        "clients_claim": True,
        "precache_urls": precache,
        "offline_fallback": fallback,
        "runtime_routes": routes,
        "estimated_precache_kb": len(precache) * 48,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_pwa_manifest":
        return audit_pwa_manifest(
            manifest=args["manifest"],
            base_url=args.get("base_url", DEFAULT_BASE_ORIGIN),
        )
    if name == "analyze_icon_matrix":
        return analyze_icon_matrix(icons=args["icons"])
    if name == "check_scope_alignment":
        return check_scope_alignment(
            manifest=args["manifest"],
            base_url=args.get("base_url", DEFAULT_BASE_ORIGIN),
        )
    if name == "generate_sw_cache_plan":
        return generate_sw_cache_plan(
            manifest=args["manifest"],
            cache_version=args.get("cache_version", "v1"),
            offline_fallback=args.get("offline_fallback", "/offline.html"),
            static_assets=args.get("static_assets"),
            api_prefixes=args.get("api_prefixes"),
            max_runtime_entries=args.get("max_runtime_entries", 80),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PWA Web Manifest & Offline Readiness Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
