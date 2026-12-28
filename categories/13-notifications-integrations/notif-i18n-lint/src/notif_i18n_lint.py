"""Multilingual Notification Locale Parity Auditor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
import unicodedata

PLUGIN_ID = "superai-notif-i18n-lint"

REQUIRED_PLURAL_FORMS = {
    "en": ("one", "other"),
    "de": ("one", "other"),
    "fr": ("one", "other"),
    "es": ("one", "other"),
    "zh": ("other",),
    "ja": ("other",),
    "ko": ("other",),
    "ar": ("zero", "one", "two", "few", "many", "other"),
    "ru": ("one", "few", "many", "other"),
}

RTL_LOCALES = ("ar", "he", "fa", "ur")
DOUBLE_BRACE_PAT = r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}"
SINGLE_BRACE_PAT = r"(?<!\{)\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}(?!\})"


def _validate_catalogs(base_locale: str, catalogs: dict[str, dict[str, Any]]) -> None:
    if not isinstance(catalogs, dict) or not catalogs:
        raise ValueError("catalogs must be a non-empty object mapping locale -> messages.")
    if base_locale not in catalogs:
        raise ValueError(f"base_locale '{base_locale}' not found in catalogs.")
    if not isinstance(catalogs[base_locale], dict):
        raise ValueError(f"Catalog for '{base_locale}' must be an object.")


def _extract_placeholders(text: str) -> set[str]:
    found = set(re.findall(DOUBLE_BRACE_PAT, text))
    found.update(re.findall(SINGLE_BRACE_PAT, text))
    return found


def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _flatten_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [str(v) for v in value.values() if isinstance(v, str)]
    return []


def audit_locale_parity(
    base_locale: str,
    catalogs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Audit target locales for missing keys, extra keys, and empty translations."""
    _validate_catalogs(base_locale, catalogs)
    base_keys = set(catalogs[base_locale].keys())
    reports: dict[str, dict[str, Any]] = {}
    total_missing = 0

    for locale, messages in sorted(catalogs.items()):
        if locale == base_locale:
            continue
        if not isinstance(messages, dict):
            raise ValueError(f"Catalog for '{locale}' must be an object.")
        loc_keys = set(messages.keys())
        missing = sorted(base_keys - loc_keys)
        extra = sorted(loc_keys - base_keys)
        empty = sorted(
            k for k, v in messages.items()
            if (isinstance(v, str) and not v.strip()) or (isinstance(v, dict) and not v)
        )
        total_missing += len(missing)
        coverage_pct = (
            round(((len(base_keys) - len(missing)) / len(base_keys)) * 100.0, 2)
            if base_keys
            else 100.0
        )
        reports[locale] = {
            "missing_keys": missing,
            "extra_keys": extra,
            "empty_keys": empty,
            "coverage_pct": coverage_pct,
            "is_rtl": locale.split("-")[0].lower() in RTL_LOCALES,
        }

    return {
        "base_locale": base_locale,
        "base_key_count": len(base_keys),
        "target_locale_count": len(reports),
        "total_missing_keys": total_missing,
        "all_parity_ok": all(
            not r["missing_keys"] and not r["extra_keys"] and not r["empty_keys"]
            for r in reports.values()
        ),
        "locales": reports,
    }


def check_placeholder_consistency(
    base_locale: str,
    catalogs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Check that {var} and {{var}} placeholders match between base and target locales."""
    _validate_catalogs(base_locale, catalogs)
    base_map = catalogs[base_locale]
    mismatches: list[dict[str, Any]] = []

    for key, base_val in sorted(base_map.items()):
        base_vars: set[str] = set()
        for text in _flatten_strings(base_val):
            base_vars.update(_extract_placeholders(text))
        for locale, messages in sorted(catalogs.items()):
            if locale == base_locale or key not in messages:
                continue
            target_val = messages[key]
            if isinstance(target_val, dict):
                for form, text in sorted(target_val.items()):
                    if not isinstance(text, str):
                        continue
                    t_vars = _extract_placeholders(text)
                    missing = sorted(base_vars - t_vars)
                    extra = sorted(t_vars - base_vars)
                    if missing or extra:
                        mismatches.append(
                            {
                                "locale": locale,
                                "key": f"{key}.{form}",
                                "missing_vars": missing,
                                "extra_vars": extra,
                            }
                        )
            elif isinstance(target_val, str):
                t_vars = _extract_placeholders(target_val)
                missing = sorted(base_vars - t_vars)
                extra = sorted(t_vars - base_vars)
                if missing or extra:
                    mismatches.append(
                        {
                            "locale": locale,
                            "key": key,
                            "missing_vars": missing,
                            "extra_vars": extra,
                        }
                    )

    return {
        "consistent": len(mismatches) == 0,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }


def audit_plural_forms(
    catalogs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Verify plural-object entries include required CLDR-style forms per locale."""
    if not isinstance(catalogs, dict) or not catalogs:
        raise ValueError("catalogs must be a non-empty object.")
    gaps: list[dict[str, Any]] = []
    plural_keys_checked = 0

    for locale, messages in sorted(catalogs.items()):
        lang = locale.split("-")[0].lower()
        required = REQUIRED_PLURAL_FORMS.get(lang, ("one", "other"))
        for key, val in sorted(messages.items()):
            if not isinstance(val, dict):
                continue
            plural_keys_checked += 1
            present = {str(k).lower() for k in val.keys()}
            missing = [f for f in required if f not in present]
            if missing:
                gaps.append(
                    {
                        "locale": locale,
                        "key": key,
                        "required_forms": list(required),
                        "present_forms": sorted(present),
                        "missing_forms": missing,
                    }
                )

    return {
        "plural_keys_checked": plural_keys_checked,
        "compliant": len(gaps) == 0,
        "gap_count": len(gaps),
        "gaps": gaps,
    }


def check_expansion_risks(
    base_locale: str,
    catalogs: dict[str, dict[str, Any]],
    max_expansion_ratio: float = 1.6,
    channel_width_cap: int = 80,
) -> dict[str, Any]:
    """Flag translations that risk UI/push truncation due to length expansion."""
    _validate_catalogs(base_locale, catalogs)
    if max_expansion_ratio <= 1.0 or channel_width_cap < 10:
        raise ValueError("max_expansion_ratio must be > 1.0 and channel_width_cap >= 10.")

    base_map = catalogs[base_locale]
    risks: list[dict[str, Any]] = []
    for key, base_val in sorted(base_map.items()):
        if not isinstance(base_val, str) or not base_val.strip():
            continue
        base_w = _display_width(base_val)
        for locale, messages in sorted(catalogs.items()):
            if locale == base_locale or key not in messages:
                continue
            t_val = messages[key]
            if not isinstance(t_val, str) or not t_val.strip():
                continue
            t_w = _display_width(t_val)
            ratio = round(t_w / base_w, 2) if base_w > 0 else 1.0
            is_rtl = locale.split("-")[0].lower() in RTL_LOCALES
            reasons: list[str] = []
            if t_w > channel_width_cap:
                reasons.append(f"exceeds_channel_cap({t_w}>{channel_width_cap})")
            if ratio > max_expansion_ratio and base_w >= 8:
                reasons.append(f"high_expansion({ratio}x)")
            if is_rtl and ("{" in t_val and "}" in t_val):
                reasons.append("rtl_bidi_placeholder_check")
            if reasons:
                risks.append(
                    {
                        "locale": locale,
                        "key": key,
                        "base_width": base_w,
                        "target_width": t_w,
                        "expansion_ratio": ratio,
                        "is_rtl": is_rtl,
                        "reasons": reasons,
                    }
                )

    return {
        "max_expansion_ratio": max_expansion_ratio,
        "channel_width_cap": channel_width_cap,
        "risk_count": len(risks),
        "risks": risks,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_locale_parity",
        "description": "Audit target notification locales for missing keys, extra keys, and empty values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_locale": {"type": "string"},
                "catalogs": {"type": "object"},
            },
            "required": ["base_locale", "catalogs"],
        },
    },
    {
        "name": "check_placeholder_consistency",
        "description": "Check {var} and {{var}} placeholder consistency across notification locales.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_locale": {"type": "string"},
                "catalogs": {"type": "object"},
            },
            "required": ["base_locale", "catalogs"],
        },
    },
    {
        "name": "audit_plural_forms",
        "description": "Check plural-object entries for required CLDR-style plural forms per locale.",
        "inputSchema": {
            "type": "object",
            "properties": {"catalogs": {"type": "object"}},
            "required": ["catalogs"],
        },
    },
    {
        "name": "check_expansion_risks",
        "description": "Flag translations exceeding visual width caps, expansion ratios, or RTL placeholder checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_locale": {"type": "string"},
                "catalogs": {"type": "object"},
                "max_expansion_ratio": {"type": "number", "default": 1.6},
                "channel_width_cap": {"type": "integer", "default": 80},
            },
            "required": ["base_locale", "catalogs"],
        },
    },
]

TOOL_HANDLERS = {
    "audit_locale_parity": audit_locale_parity,
    "check_placeholder_consistency": check_placeholder_consistency,
    "audit_plural_forms": audit_plural_forms,
    "check_expansion_risks": check_expansion_risks,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multilingual Notification Locale Parity CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
