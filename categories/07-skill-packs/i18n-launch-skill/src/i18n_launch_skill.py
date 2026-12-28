"""Offline global localization and RTL/CJK launch-readiness review toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-i18n-launch-skill"

_EXPANSION_FACTORS = {
    "de-de": 1.35,
    "fr-fr": 1.25,
    "es-es": 1.25,
    "pt-br": 1.20,
    "it-it": 1.25,
    "ru-ru": 1.30,
    "ar": 1.25,
    "he": 1.10,
    "ja-jp": 0.90,
    "zh-cn": 0.65,
    "zh-tw": 0.65,
    "ko-kr": 0.85,
}
_RTL_LOCALES = {"ar", "he", "fa", "ur"}
_CJK_LOCALES = {"zh-cn", "zh-tw", "ja-jp", "ko-kr"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_locale_formats",
        "description": "Audit date, number, currency, pluralization, and concatenation safety.",
        "input_schema": {
            "type": "object",
            "properties": {
                "locale_aware_dates": {"type": "boolean"},
                "locale_aware_numbers": {"type": "boolean"},
                "locale_aware_currency": {"type": "boolean"},
                "uses_icu_plurals": {"type": "boolean"},
                "no_string_concat": {"type": "boolean"},
                "utf8_end_to_end": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_ui_expansion_rtl",
        "description": "Audit RTL logical CSS properties, bidi isolation, CJK fonts, and expansion room.",
        "input_schema": {
            "type": "object",
            "properties": {
                "target_locales": {"type": "array", "items": {"type": "string"}},
                "logical_css_props": {"type": "boolean"},
                "bidi_isolation": {"type": "boolean"},
                "cjk_font_fallback": {"type": "boolean"},
                "expansion_buffer_pct": {"type": "number"},
                "mirrors_directional_icons": {"type": "boolean"},
            },
            "required": ["target_locales"],
        },
    },
    {
        "name": "compute_string_expansion",
        "description": "Estimate translated string lengths across locales vs container character caps.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source_text": {"type": "string"},
                "max_container_chars": {"type": "integer"},
                "target_locales": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source_text", "max_container_chars"],
        },
    },
    {
        "name": "audit_legal_and_qa_matrix",
        "description": "Audit localized legal docs, pseudo-l10n, screenshot QA, and native reviews.",
        "input_schema": {
            "type": "object",
            "properties": {
                "locales": {"type": "array", "items": {"type": "object"}},
                "pseudo_l10n_passed": {"type": "boolean"},
            },
            "required": ["locales"],
        },
    },
    {
        "name": "render_i18n_review",
        "description": "Render a Markdown global localization & RTL/CJK launch-readiness report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "product_name": {"type": "string"},
                "formats": {"type": "object"},
                "layout": {"type": "object"},
                "qa_matrix": {"type": "object"},
            },
            "required": ["product_name"],
        },
    },
]


def _audit_locale_formats(args: dict[str, Any]) -> dict[str, Any]:
    dates = bool(args.get("locale_aware_dates", False))
    nums = bool(args.get("locale_aware_numbers", False))
    curr = bool(args.get("locale_aware_currency", False))
    plurals = bool(args.get("uses_icu_plurals", False))
    no_concat = bool(args.get("no_string_concat", False))
    utf8 = bool(args.get("utf8_end_to_end", True))

    blockers: list[str] = []
    warnings: list[str] = []

    if not utf8:
        blockers.append("UTF-8 must be enforced end-to-end across DB, API, and UI.")
    if not curr:
        blockers.append("Currency formatting must be locale-aware with explicit ISO 4217 currency code.")
    if not dates:
        warnings.append("Replace hardcoded date strings with Intl/CLDR locale-aware date formatters.")
    if not nums:
        warnings.append("Use locale-aware decimal and thousands separators.")
    if not plurals:
        blockers.append("Use ICU/CLDR plural rules (avoid naive 'count == 1 ? s : es' logic).")
    if not no_concat:
        warnings.append("Avoid concatenating translated sentence fragments; use full message templates.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_ui_expansion_rtl(args: dict[str, Any]) -> dict[str, Any]:
    raw_locs = args.get("target_locales")
    if not isinstance(raw_locs, list) or not raw_locs:
        raise ValueError("target_locales must be a non-empty list")
    locs = [str(l).strip().lower() for l in raw_locs if str(l).strip()]
    needs_rtl = any(l.split("-")[0] in _RTL_LOCALES for l in locs)
    needs_cjk = any(l in _CJK_LOCALES or l.split("-")[0] in {"zh", "ja", "ko"} for l in locs)

    logical_css = bool(args.get("logical_css_props", False))
    bidi = bool(args.get("bidi_isolation", False))
    cjk_font = bool(args.get("cjk_font_fallback", False))
    buffer_pct = float(args.get("expansion_buffer_pct", 0.0))
    mirror_icons = bool(args.get("mirrors_directional_icons", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if needs_rtl:
        if not logical_css:
            blockers.append("RTL locales require logical CSS properties (inline-start/inline-end) instead of left/right.")
        if not bidi:
            blockers.append("RTL locales require bidi isolation around dynamic LTR tokens/numbers.")
        if not mirror_icons:
            warnings.append("Mirror directional icons (arrows, chevrons, back buttons) in RTL mode.")
    if needs_cjk and not cjk_font:
        blockers.append("CJK locales require verified CJK fallback fonts and line-height headroom.")
    if buffer_pct < 30.0:
        warnings.append(f"Expansion buffer ({buffer_pct}%) < 30% risks truncation for German/French/Russian strings.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "needs_rtl": needs_rtl,
        "needs_cjk": needs_cjk,
        "expansion_buffer_pct": buffer_pct,
        "blockers": blockers,
        "warnings": warnings,
    }


def _compute_string_expansion(args: dict[str, Any]) -> dict[str, Any]:
    src = str(args.get("source_text", ""))
    if not src:
        raise ValueError("source_text must be non-empty")
    cap = int(args.get("max_container_chars", 0))
    if cap <= 0:
        raise ValueError("max_container_chars must be positive")
    raw_locs = args.get("target_locales", ["de-DE", "fr-FR", "ar", "ja-JP", "zh-CN"])
    if not isinstance(raw_locs, list) or not raw_locs:
        raise ValueError("target_locales must be a non-empty list")

    base_len = len(src)
    projections: list[dict[str, Any]] = []
    overflow_locales: list[str] = []

    for loc in raw_locs:
        code = str(loc).strip()
        factor = _EXPANSION_FACTORS.get(code.lower(), 1.25)
        est = int(math.ceil(base_len * factor))
        overflow = est > cap
        if overflow:
            overflow_locales.append(code)
        projections.append({
            "locale": code,
            "factor": factor,
            "estimated_chars": est,
            "overflow": overflow,
            "margin_chars": cap - est,
        })

    return {
        "source_length": base_len,
        "max_container_chars": cap,
        "overflow_locales": overflow_locales,
        "status": "CONDITIONAL" if overflow_locales else "READY",
        "projections": projections,
    }


def _audit_legal_and_qa_matrix(args: dict[str, Any]) -> dict[str, Any]:
    locales = args.get("locales")
    if not isinstance(locales, list) or not locales:
        raise ValueError("locales must be a non-empty list")
    pseudo = bool(args.get("pseudo_l10n_passed", False))

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    if not pseudo:
        warnings.append("Run pseudo-localization before freezing strings to catch truncation and hardcoded text.")

    for entry in locales:
        if not isinstance(entry, dict) or not entry.get("code"):
            raise ValueError("each locale requires a code")
        code = str(entry["code"]).strip()
        legal_ok = bool(entry.get("legal_localized", False))
        shot_qa = bool(entry.get("screenshot_qa", False))
        native_ok = bool(entry.get("native_review", False))
        cov_pct = float(entry.get("translation_coverage_pct", 0.0))

        issues: list[str] = []
        if cov_pct < 100.0:
            issues.append("incomplete_strings")
            blockers.append(f"Locale '{code}' translation coverage is {cov_pct}% (< 100%).")
        if not legal_ok:
            issues.append("missing_legal_copy")
            blockers.append(f"Locale '{code}' is missing localized Terms/Privacy legal copy.")
        if not shot_qa:
            issues.append("missing_screenshot_qa")
            warnings.append(f"Locale '{code}' has not completed in-context screenshot QA.")
        if not native_ok:
            issues.append("missing_native_review")
            warnings.append(f"Locale '{code}' lacks native-speaker linguistic sign-off.")

        details.append({"code": code, "coverage_pct": cov_pct, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_locales": len(locales),
        "pseudo_l10n_passed": pseudo,
        "blockers": blockers,
        "warnings": warnings,
        "locales": details,
    }


def _render_i18n_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("product_name", "")).strip()
    if not name:
        raise ValueError("product_name is required")

    sections: list[str] = [f"# Global Localization & RTL/CJK Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("formats"), dict):
        r = _audit_locale_formats(args["formats"])
        statuses.append(r["status"])
        sections.extend(["## 1. Locale Formats & Plurals", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("layout"), dict):
        r = _audit_ui_expansion_rtl(args["layout"])
        statuses.append(r["status"])
        sections.extend(["## 2. UI Expansion, RTL & CJK", f"- Status: **{r['status']}** (RTL `{r['needs_rtl']}`, CJK `{r['needs_cjk']}`, buffer `{r['expansion_buffer_pct']}%`)", ""])
    if isinstance(args.get("qa_matrix"), dict):
        r = _audit_legal_and_qa_matrix(args["qa_matrix"])
        statuses.append(r["status"])
        sections.extend(["## 3. Legal Copy & QA Matrix", f"- Status: **{r['status']}** (`{r['total_locales']}` locales, pseudo-l10n `{r['pseudo_l10n_passed']}`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "product_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_locale_formats": _audit_locale_formats,
    "audit_ui_expansion_rtl": _audit_ui_expansion_rtl,
    "compute_string_expansion": _compute_string_expansion,
    "audit_legal_and_qa_matrix": _audit_legal_and_qa_matrix,
    "render_i18n_review": _render_i18n_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="i18n-launch-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
