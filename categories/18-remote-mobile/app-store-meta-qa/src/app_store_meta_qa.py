"""iOS/Android Store Listing Metadata Auditor - stdlib only.

Audits App Store and Google Play titles, subtitles, keyword byte limits,
bilingual release notes, screenshot specs, and placeholder hygiene.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-app-store-meta-qa"

PLATFORM_LIMITS: dict[str, dict[str, int]] = {
    "ios": {
        "title": 30,
        "subtitle": 30,
        "promotional_text": 170,
        "description": 4000,
        "release_notes": 4000,
        "keywords_bytes": 100,
        "min_screenshots": 3,
        "max_screenshots": 10,
        "min_short_edge": 1080,
    },
    "android": {
        "title": 30,
        "short_description": 80,
        "description": 4000,
        "release_notes": 500,
        "min_screenshots": 2,
        "max_screenshots": 8,
        "min_short_edge": 1080,
    },
}

_PLACEHOLDER_PATTERNS = (
    r"\bTODO\b",
    r"\bTBD\b",
    r"\bFIXME\b",
    r"\blorem\s+ipsum\b",
    r"\[insert\s+[^\]]+\]",
    r"\{\{[^}]+\}\}",
)
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_store_listing",
        "description": "Audit iOS App Store or Google Play listing metadata limits, placeholders, policy URLs, and compute readiness score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string", "enum": ["ios", "android"], "description": "Target store platform."},
                "listing": {"type": "object", "description": "Listing fields (title, subtitle/short_description, description, keywords, release_notes, privacy_url)."},
            },
            "required": ["platform", "listing"],
        },
    },
    {
        "name": "optimize_ios_keywords",
        "description": "Deduplicate iOS keywords, strip terms already present in title/subtitle, and pack within the 100-byte UTF-8 cap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keywords": {"type": "string", "description": "Comma-separated keyword string."},
                "title": {"type": "string", "description": "App title for overlap removal."},
                "subtitle": {"type": "string", "description": "Optional app subtitle for overlap removal."},
                "max_bytes": {"type": "integer", "description": "UTF-8 byte budget (default 100)."},
            },
            "required": ["keywords"],
        },
    },
    {
        "name": "audit_screenshot_specs",
        "description": "Validate screenshot counts, orientations, and minimum resolutions for iOS or Android store listings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string", "enum": ["ios", "android"], "description": "Target store platform."},
                "screenshots": {"type": "array", "description": "List of {name, width, height, locale} screenshot specs."},
            },
            "required": ["platform", "screenshots"],
        },
    },
    {
        "name": "check_release_notes_parity",
        "description": "Verify bilingual/localized release notes length limits, missing locales, and placeholder hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string", "enum": ["ios", "android"], "description": "Target store platform."},
                "notes_by_locale": {"type": "object", "description": "Mapping of locale code -> release notes text."},
                "required_locales": {"type": "array", "items": {"type": "string"}, "description": "Optional required locale codes."},
            },
            "required": ["platform", "notes_by_locale"],
        },
    },
]


def _find_placeholders(text: str) -> list[str]:
    hits: list[str] = []
    for pat in _PLACEHOLDER_PATTERNS:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            hits.append(m.group(0))
    return hits


def audit_store_listing(platform: str, listing: dict[str, Any]) -> dict[str, Any]:
    """Audit iOS or Android store listing metadata and compute readiness score."""
    plat = str(platform or "").strip().lower()
    if plat not in PLATFORM_LIMITS:
        raise ValueError(f"Unsupported platform '{plat}'")
    if not isinstance(listing, dict):
        raise ValueError("listing must be an object")

    limits = PLATFORM_LIMITS[plat]
    findings: list[dict[str, str]] = []
    score = 100

    def _penalize(rule_id: str, severity: str, points: int, field: str, message: str) -> None:
        nonlocal score
        score = max(0, score - points)
        findings.append({"rule_id": rule_id, "severity": severity, "field": field, "message": message})

    title = str(listing.get("title") or "").strip()
    if not title:
        _penalize("ASM-001", "HIGH", 25, "title", "Missing app title.")
    elif len(title) > limits["title"]:
        _penalize("ASM-002", "HIGH", 15, "title", f"Title length ({len(title)}) exceeds {plat} limit ({limits['title']}).")

    if plat == "ios":
        sub = str(listing.get("subtitle") or "").strip()
        if not sub:
            _penalize("ASM-003", "LOW", 4, "subtitle", "Subtitle omitted; recommended for clarity and search indexing.")
        elif len(sub) > limits["subtitle"]:
            _penalize("ASM-004", "HIGH", 12, "subtitle", f"Subtitle length ({len(sub)}) exceeds 30 chars.")
        promo = str(listing.get("promotional_text") or "").strip()
        if len(promo) > limits["promotional_text"]:
            _penalize("ASM-005", "HIGH", 8, "promotional_text", f"Promotional text ({len(promo)}) exceeds 170 chars.")
        kw = str(listing.get("keywords") or "").strip()
        if kw:
            kw_bytes = len(kw.encode("utf-8"))
            if kw_bytes > limits["keywords_bytes"]:
                _penalize("ASM-006", "HIGH", 12, "keywords", f"iOS keywords ({kw_bytes} bytes) exceed 100-byte limit.")
            if ", " in kw:
                _penalize("ASM-007", "LOW", 2, "keywords", "Avoid spaces after commas in iOS keywords to save bytes.")
    else:
        sdesc = str(listing.get("short_description") or "").strip()
        if not sdesc:
            _penalize("ASM-008", "HIGH", 15, "short_description", "Missing Android short_description.")
        elif len(sdesc) > limits["short_description"]:
            _penalize("ASM-009", "HIGH", 12, "short_description", f"short_description ({len(sdesc)}) exceeds 80 chars.")

    desc = str(listing.get("description") or "").strip()
    if not desc:
        _penalize("ASM-010", "HIGH", 20, "description", "Missing app description.")
    elif len(desc) > limits["description"]:
        _penalize("ASM-011", "HIGH", 12, "description", f"Description ({len(desc)}) exceeds 4000 chars.")

    rn = str(listing.get("release_notes") or "").strip()
    if rn and len(rn) > limits["release_notes"]:
        _penalize("ASM-012", "HIGH", 10, "release_notes", f"Release notes ({len(rn)}) exceed {limits['release_notes']} chars.")

    privacy = str(listing.get("privacy_url") or "").strip()
    if not privacy:
        _penalize("ASM-013", "HIGH", 15, "privacy_url", "Missing required privacy_url.")
    elif not privacy.startswith("https://"):
        _penalize("ASM-014", "HIGH", 12, "privacy_url", "privacy_url must use HTTPS.")

    for fname in ("title", "subtitle", "short_description", "description", "release_notes"):
        val = str(listing.get(fname) or "")
        for hit in _find_placeholders(val):
            _penalize("ASM-015", "HIGH", 10, fname, f"Placeholder token '{hit}' left in {fname}.")

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "platform": plat,
        "score": score,
        "grade": "A" if score >= 90 else ("B" if score >= 80 else ("C" if score >= 70 else "D")),
        "high_count": high_count,
        "findings": findings,
    }


def optimize_ios_keywords(
    keywords: str,
    title: str = "",
    subtitle: str = "",
    max_bytes: int = 100,
) -> dict[str, Any]:
    """Deduplicate iOS keywords, strip title/subtitle overlaps, and pack within byte cap."""
    cap = max(20, min(200, int(max_bytes)))
    stop_tokens = {
        tok.lower()
        for tok in re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", f"{title} {subtitle}")
        if tok
    }

    raw_items = [k.strip().lower() for k in str(keywords or "").split(",") if k.strip()]
    seen: set[str] = set()
    kept: list[str] = []
    dropped_dup: list[str] = []
    dropped_overlap: list[str] = []
    dropped_overflow: list[str] = []

    current_bytes = 0
    for kw in raw_items:
        if kw in seen:
            dropped_dup.append(kw)
            continue
        seen.add(kw)
        if kw in stop_tokens:
            dropped_overlap.append(kw)
            continue
        add_len = len(kw.encode("utf-8")) + (1 if kept else 0)
        if current_bytes + add_len > cap:
            dropped_overflow.append(kw)
            continue
        kept.append(kw)
        current_bytes += add_len

    packed = ",".join(kept)
    return {
        "packed_keywords": packed,
        "used_bytes": len(packed.encode("utf-8")),
        "max_bytes": cap,
        "remaining_bytes": cap - len(packed.encode("utf-8")),
        "kept_count": len(kept),
        "dropped_duplicates": dropped_dup,
        "dropped_title_overlaps": dropped_overlap,
        "dropped_overflow": dropped_overflow,
    }


def audit_screenshot_specs(
    platform: str,
    screenshots: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate screenshot count, orientations, and minimum resolution."""
    plat = str(platform or "").strip().lower()
    if plat not in PLATFORM_LIMITS:
        raise ValueError(f"Unsupported platform '{plat}'")
    if not isinstance(screenshots, list):
        raise ValueError("screenshots must be a list")

    limits = PLATFORM_LIMITS[plat]
    findings: list[dict[str, str]] = []
    orientations: set[str] = set()

    if len(screenshots) < limits["min_screenshots"]:
        findings.append({"rule_id": "ASM-SCR-001", "severity": "HIGH", "message": f"Only {len(screenshots)} screenshot(s); {plat} requires at least {limits['min_screenshots']}."})
    if len(screenshots) > limits["max_screenshots"]:
        findings.append({"rule_id": "ASM-SCR-002", "severity": "HIGH", "message": f"{len(screenshots)} screenshots exceed {plat} max of {limits['max_screenshots']}."})

    for idx, sc in enumerate(screenshots):
        if not isinstance(sc, dict):
            continue
        sname = str(sc.get("name") or f"shot-{idx + 1}")
        w = int(sc.get("width", 0))
        h = int(sc.get("height", 0))
        if w <= 0 or h <= 0:
            findings.append({"rule_id": "ASM-SCR-003", "severity": "HIGH", "message": f"Screenshot '{sname}' has invalid dimensions {w}x{h}."})
            continue
        short_edge = min(w, h)
        if short_edge < limits["min_short_edge"]:
            findings.append({"rule_id": "ASM-SCR-004", "severity": "MEDIUM", "message": f"Screenshot '{sname}' ({w}x{h}) short edge below recommended {limits['min_short_edge']}px."})
        orientations.add("landscape" if w > h else "portrait")

    if len(orientations) > 1:
        findings.append({"rule_id": "ASM-SCR-005", "severity": "LOW", "message": "Mixed portrait and landscape screenshots detected; ensure store carousel layout matches."})

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "platform": plat,
        "screenshot_count": len(screenshots),
        "orientations": sorted(orientations),
        "findings": findings,
    }


def check_release_notes_parity(
    platform: str,
    notes_by_locale: dict[str, str],
    required_locales: list[str] | None = None,
) -> dict[str, Any]:
    """Validate localized release notes length, presence, and placeholder hygiene."""
    plat = str(platform or "").strip().lower()
    if plat not in PLATFORM_LIMITS:
        raise ValueError(f"Unsupported platform '{plat}'")
    if not isinstance(notes_by_locale, dict) or not notes_by_locale:
        raise ValueError("notes_by_locale must be a non-empty object")

    cap = PLATFORM_LIMITS[plat]["release_notes"]
    findings: list[dict[str, str]] = []
    for req in (required_locales or []):
        if req not in notes_by_locale or not str(notes_by_locale[req]).strip():
            findings.append({"rule_id": "ASM-RN-001", "severity": "HIGH", "message": f"Missing release notes for required locale '{req}'."})

    stats: dict[str, int] = {}
    for loc, text in sorted(notes_by_locale.items()):
        clean = str(text or "").strip()
        stats[loc] = len(clean)
        if not clean:
            findings.append({"rule_id": "ASM-RN-002", "severity": "HIGH", "message": f"Locale '{loc}' release notes are empty."})
        elif len(clean) > cap:
            findings.append({"rule_id": "ASM-RN-003", "severity": "HIGH", "message": f"Locale '{loc}' release notes ({len(clean)}) exceed {plat} limit ({cap})."})
        for hit in _find_placeholders(clean):
            findings.append({"rule_id": "ASM-RN-004", "severity": "HIGH", "message": f"Locale '{loc}' contains placeholder '{hit}'."})

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "platform": plat,
        "limit_chars": cap,
        "lengths": stats,
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_store_listing":
        return audit_store_listing(platform=args["platform"], listing=args["listing"])
    if name == "optimize_ios_keywords":
        return optimize_ios_keywords(
            keywords=args["keywords"],
            title=args.get("title", ""),
            subtitle=args.get("subtitle", ""),
            max_bytes=args.get("max_bytes", 100),
        )
    if name == "audit_screenshot_specs":
        return audit_screenshot_specs(platform=args["platform"], screenshots=args["screenshots"])
    if name == "check_release_notes_parity":
        return check_release_notes_parity(
            platform=args["platform"],
            notes_by_locale=args["notes_by_locale"],
            required_locales=args.get("required_locales"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="iOS/Android Store Listing Metadata Auditor CLI")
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
