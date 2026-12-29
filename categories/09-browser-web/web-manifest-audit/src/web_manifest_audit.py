"""Pure-stdlib PWA manifest.webmanifest validator, icon checker, differ, and generator."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-web-manifest-audit"

_INSTALLABLE_DISPLAY: frozenset[str] = frozenset({
    "standalone",
    "fullscreen",
    "minimal-ui",
    "window-controls-overlay",
})
_ALL_DISPLAY: frozenset[str] = _INSTALLABLE_DISPLAY | {"browser"}
_VALID_ORIENTATIONS: frozenset[str] = frozenset({
    "any", "natural", "landscape", "landscape-primary", "landscape-secondary",
    "portrait", "portrait-primary", "portrait-secondary",
})
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_SIZE_RE = re.compile(r"^(\d+)x(\d+)$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_web_manifest",
        "description": "Parse and normalize a PWA manifest.webmanifest JSON string or object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"description": "manifest.webmanifest JSON object or raw JSON string."},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "audit_pwa_installability",
        "description": "Audit a PWA manifest for installability blockers, warnings, score, and grade.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"description": "manifest.webmanifest JSON object or raw JSON string."},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "validate_icon_set",
        "description": "Validate PWA manifest icons for 192x192/512x512 coverage, square aspect ratios, maskable purpose, and duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["icons"],
        },
    },
    {
        "name": "generate_web_manifest",
        "description": "Generate an installable PWA manifest.webmanifest JSON document from basic app metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "short_name": {"type": "string"},
                "description": {"type": "string"},
                "start_url": {"type": "string"},
                "scope": {"type": "string"},
                "display": {"type": "string"},
                "theme_color": {"type": "string"},
                "background_color": {"type": "string"},
                "icons": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["name"],
        },
    },
    {
        "name": "diff_web_manifests",
        "description": "Compare two manifest.webmanifest revisions for breaking identity/scope changes and score deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"description": "Baseline manifest JSON object or string."},
                "candidate": {"description": "Candidate manifest JSON object or string."},
            },
            "required": ["baseline", "candidate"],
        },
    },
]


def _load_manifest(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid manifest JSON: {exc}") from exc
    elif isinstance(raw, dict):
        data = raw
    else:
        raise ValueError("manifest must be a JSON object or string")
    if not isinstance(data, dict):
        raise ValueError("manifest root must be a JSON object")
    return data


def _is_valid_color(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    v = value.strip()
    return bool(_HEX_COLOR_RE.match(v)) or v.lower() in {"white", "black", "transparent"}


def parse_web_manifest(manifest: Any) -> dict[str, Any]:
    """Parse and summarize a manifest.webmanifest document."""
    data = _load_manifest(manifest)
    icons = data.get("icons") if isinstance(data.get("icons"), list) else []
    shortcuts = data.get("shortcuts") if isinstance(data.get("shortcuts"), list) else []
    screenshots = data.get("screenshots") if isinstance(data.get("screenshots"), list) else []
    return {
        "id": data.get("id"),
        "name": data.get("name"),
        "short_name": data.get("short_name"),
        "description": data.get("description"),
        "lang": data.get("lang"),
        "start_url": data.get("start_url"),
        "scope": data.get("scope"),
        "display": data.get("display"),
        "orientation": data.get("orientation"),
        "theme_color": data.get("theme_color"),
        "background_color": data.get("background_color"),
        "icon_count": len(icons),
        "shortcut_count": len(shortcuts),
        "screenshot_count": len(screenshots),
        "categories": data.get("categories") if isinstance(data.get("categories"), list) else [],
        "raw_keys": sorted(data.keys()),
    }


def validate_icon_set(icons: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate PWA icons for sizes, MIME types, square aspect, and maskable purpose."""
    if not isinstance(icons, list):
        raise ValueError("icons must be a list of objects")
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    seen_srcs: Counter[tuple[str, str, str]] = Counter()
    has_192 = False
    has_512 = False
    has_maskable = False
    parsed_sizes: list[str] = []

    for idx, icon in enumerate(icons):
        if not isinstance(icon, dict):
            errors.append({"code": "invalid_icon_entry", "message": f"icons[{idx}] must be an object"})
            continue
        src = str(icon.get("src", "")).strip()
        sizes = str(icon.get("sizes", "")).strip()
        mime = str(icon.get("type", "")).strip().lower()
        purpose = str(icon.get("purpose", "any")).strip().lower()
        if not src:
            errors.append({"code": "missing_icon_src", "message": f"icons[{idx}] is missing 'src'"})
        if not sizes:
            warnings.append({"code": "missing_icon_sizes", "message": f"icons[{idx}] is missing 'sizes'"})
        else:
            for tok in sizes.split():
                if tok.lower() == "any":
                    has_192 = True
                    has_512 = True
                    parsed_sizes.append("any")
                    continue
                m = _SIZE_RE.match(tok)
                if not m:
                    errors.append({"code": "invalid_icon_size", "message": f"Invalid icon size '{tok}' in icons[{idx}]"})
                    continue
                w, h = int(m.group(1)), int(m.group(2))
                if w != h:
                    warnings.append({"code": "non_square_icon", "message": f"Icon '{src}' size {tok} is not square"})
                if w >= 192 and h >= 192:
                    has_192 = True
                if w >= 512 and h >= 512:
                    has_512 = True
                parsed_sizes.append(f"{w}x{h}")
        if not mime:
            warnings.append({"code": "missing_icon_type", "message": f"icons[{idx}] should declare MIME 'type'"})
        if "maskable" in purpose.split():
            has_maskable = True
        seen_srcs[(src, sizes, purpose)] += 1

    for key, cnt in sorted(seen_srcs.items()):
        if cnt > 1 and key[0]:
            warnings.append({"code": "duplicate_icon", "message": f"Duplicate icon entry for '{key[0]}' ({key[1]})"})

    if not has_192:
        errors.append({"code": "missing_icon_192", "message": "Installable PWAs require an icon at least 192x192"})
    if not has_512:
        errors.append({"code": "missing_icon_512", "message": "Installable PWAs require an icon at least 512x512"})
    if icons and not has_maskable:
        warnings.append({"code": "missing_maskable_icon", "message": "Add a maskable icon for adaptive OS launchers"})

    return {
        "icon_count": len(icons),
        "has_192": has_192,
        "has_512": has_512,
        "has_maskable": has_maskable,
        "sizes_found": sorted(set(parsed_sizes)),
        "errors": errors,
        "warnings": warnings,
    }


def _scope_contains(scope: str, start_url: str) -> bool:
    s_path = urlsplit(scope).path or "/"
    u_path = urlsplit(start_url).path or "/"
    if not s_path.startswith("/"):
        s_path = f"/{s_path}"
    if not u_path.startswith("/"):
        u_path = f"/{u_path}"
    return u_path.startswith(s_path)


def audit_pwa_installability(manifest: Any) -> dict[str, Any]:
    """Audit a PWA manifest for installability blockers, warnings, and readiness score."""
    data = _load_manifest(manifest)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    name = str(data.get("name") or "").strip()
    short_name = str(data.get("short_name") or "").strip()
    if not name and not short_name:
        errors.append({"code": "missing_name", "message": "Manifest must define 'name' or 'short_name'"})
    if name and not short_name:
        warnings.append({"code": "missing_short_name", "message": "Add 'short_name' (<=12 chars) for home screen labels"})
    elif len(short_name) > 15:
        warnings.append({"code": "long_short_name", "message": f"'short_name' ({len(short_name)} chars) may truncate on launchers"})

    if not data.get("id"):
        warnings.append({"code": "missing_id", "message": "Set explicit 'id' to stabilize app identity across start_url edits"})

    start_url = str(data.get("start_url") or "").strip()
    if not start_url:
        errors.append({"code": "missing_start_url", "message": "Manifest must specify 'start_url'"})

    scope = str(data.get("scope") or "").strip()
    if scope and start_url and not _scope_contains(scope, start_url):
        errors.append({"code": "start_url_outside_scope", "message": f"start_url '{start_url}' is outside scope '{scope}'"})

    display = str(data.get("display") or "").strip().lower()
    if not display:
        errors.append({"code": "missing_display", "message": "Set 'display' (e.g. standalone) for installability"})
    elif display not in _ALL_DISPLAY:
        errors.append({"code": "invalid_display", "message": f"Invalid display value '{display}'"})
    elif display not in _INSTALLABLE_DISPLAY:
        errors.append({"code": "display_not_installable", "message": "display='browser' does not trigger PWA install prompt"})

    orientation = str(data.get("orientation") or "").strip().lower()
    if orientation and orientation not in _VALID_ORIENTATIONS:
        warnings.append({"code": "invalid_orientation", "message": f"Unknown orientation '{orientation}'"})

    for cfield in ("theme_color", "background_color"):
        if not data.get(cfield):
            warnings.append({"code": f"missing_{cfield}", "message": f"Add '{cfield}' for seamless splash/status bar styling"})
        elif not _is_valid_color(data[cfield]):
            errors.append({"code": f"invalid_{cfield}", "message": f"Invalid color value for '{cfield}': '{data[cfield]}'"})

    if not data.get("description"):
        warnings.append({"code": "missing_description", "message": "Add 'description' for richer install dialogs"})

    icons = data.get("icons") if isinstance(data.get("icons"), list) else []
    icon_report = validate_icon_set(icons)
    errors.extend(icon_report["errors"])
    warnings.extend(icon_report["warnings"])

    shortcuts = data.get("shortcuts")
    if isinstance(shortcuts, list):
        for idx, sc in enumerate(shortcuts):
            if not isinstance(sc, dict) or not sc.get("name") or not sc.get("url"):
                errors.append({"code": "invalid_shortcut", "message": f"shortcuts[{idx}] must define 'name' and 'url'"})

    screenshots = data.get("screenshots")
    if isinstance(screenshots, list):
        for idx, shot in enumerate(screenshots):
            if not isinstance(shot, dict) or not shot.get("src") or not shot.get("sizes"):
                warnings.append({"code": "incomplete_screenshot", "message": f"screenshots[{idx}] should define 'src' and 'sizes'"})

    score = max(0, 100 - len(errors) * 18 - len(warnings) * 5)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "installable": len(errors) == 0,
        "score": score,
        "grade": grade,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "icons": icon_report,
    }


def generate_web_manifest(
    name: str,
    short_name: str | None = None,
    description: str = "",
    start_url: str = "/",
    scope: str = "/",
    display: str = "standalone",
    theme_color: str = "#0f172a",
    background_color: str = "#ffffff",
    icons: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate a clean, installable manifest.webmanifest JSON object."""
    if not str(name).strip():
        raise ValueError("name must be a non-empty string")
    sn = (short_name or name.strip()[:12]).strip()
    icon_list = icons if isinstance(icons, list) and icons else [
        {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
    ]
    doc: dict[str, Any] = {
        "id": start_url,
        "name": name.strip(),
        "short_name": sn,
        "description": description.strip() or f"{name.strip()} progressive web application.",
        "start_url": start_url,
        "scope": scope,
        "display": display,
        "theme_color": theme_color,
        "background_color": background_color,
        "icons": icon_list,
    }
    audit = audit_pwa_installability(doc)
    return {
        "manifest": doc,
        "manifest_json": json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
        "audit": audit,
    }


def diff_web_manifests(baseline: Any, candidate: Any) -> dict[str, Any]:
    """Compare two manifest revisions for breaking changes and score delta."""
    base = _load_manifest(baseline)
    cand = _load_manifest(candidate)
    base_audit = audit_pwa_installability(base)
    cand_audit = audit_pwa_installability(cand)

    breaking: list[dict[str, Any]] = []
    for field in ("id", "scope", "start_url"):
        if base.get(field) != cand.get(field):
            breaking.append({"field": field, "baseline": base.get(field), "candidate": cand.get(field)})

    added_keys = sorted(set(cand) - set(base))
    removed_keys = sorted(set(base) - set(cand))
    changed_keys = sorted(k for k in set(base) & set(cand) if base[k] != cand[k])

    return {
        "has_breaking_changes": bool(breaking),
        "breaking_changes": breaking,
        "added_keys": added_keys,
        "removed_keys": removed_keys,
        "changed_keys": changed_keys,
        "score_baseline": base_audit["score"],
        "score_candidate": cand_audit["score"],
        "score_delta": cand_audit["score"] - base_audit["score"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_web_manifest":
            res = parse_web_manifest(args["manifest"])
        elif tool_name == "audit_pwa_installability":
            res = audit_pwa_installability(args["manifest"])
        elif tool_name == "validate_icon_set":
            res = validate_icon_set(args["icons"])
        elif tool_name == "generate_web_manifest":
            res = generate_web_manifest(
                name=args["name"],
                short_name=args.get("short_name"),
                description=str(args.get("description", "")),
                start_url=str(args.get("start_url", "/")),
                scope=str(args.get("scope", "/")),
                display=str(args.get("display", "standalone")),
                theme_color=str(args.get("theme_color", "#0f172a")),
                background_color=str(args.get("background_color", "#ffffff")),
                icons=args.get("icons"),
            )
        elif tool_name == "diff_web_manifests":
            res = diff_web_manifests(args["baseline"], args["candidate"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline PWA manifest auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
