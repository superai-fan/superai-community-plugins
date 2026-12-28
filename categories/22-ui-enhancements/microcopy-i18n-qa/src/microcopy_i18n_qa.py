"""Pure-stdlib UI i18n key parity, placeholder, pluralization, and layout expansion QA auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-microcopy-i18n-qa"

# Expected CLDR cardinal plural categories by primary language tag
_CLDR_PLURALS: dict[str, tuple[str, ...]] = {
    "en": ("one", "other"),
    "de": ("one", "other"),
    "fr": ("one", "other"),
    "es": ("one", "other"),
    "it": ("one", "other"),
    "pt": ("one", "other"),
    "nl": ("one", "other"),
    "zh": ("other",),
    "ja": ("other",),
    "ko": ("other",),
    "vi": ("other",),
    "ru": ("one", "few", "many", "other"),
    "pl": ("one", "few", "many", "other"),
    "ar": ("zero", "one", "two", "few", "many", "other"),
}

_PLURAL_CATEGORIES = {"zero", "one", "two", "few", "many", "other"}

# Typical horizontal expansion ratio relative to concise English UI copy
_PROJECTED_EXPANSION: dict[str, float] = {
    "en": 1.0,
    "de": 1.35,
    "fr": 1.25,
    "es": 1.22,
    "ru": 1.28,
    "it": 1.20,
    "pt": 1.22,
    "zh": 0.72,
    "ja": 0.90,
    "ko": 0.85,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_locale_keys",
        "description": "Compare a base locale JSON tree against target locales for missing/orphan/empty keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "object"},
                "targets": {"type": "object", "description": "Map of locale code -> locale JSON object."},
                "base_locale": {"type": "string", "default": "en"},
            },
            "required": ["base", "targets"],
        },
    },
    {
        "name": "check_placeholder_parity",
        "description": "Verify interpolation placeholders and inline markup tags match across base and target.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "object"},
                "target": {"type": "object"},
            },
            "required": ["base", "target"],
        },
    },
    {
        "name": "audit_expansion_risk",
        "description": "Evaluate visual width expansion ratios and potential UI truncation risks across locales.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "object"},
                "targets": {"type": "object"},
                "threshold_ratio": {"type": "number", "default": 1.35},
            },
            "required": ["base", "targets"],
        },
    },
    {
        "name": "check_plural_coverage",
        "description": "Check pluralized key groups against target locale CLDR plural category requirements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "locale": {"type": "string"},
                "bundle": {"type": "object"},
            },
            "required": ["locale", "bundle"],
        },
    },
]


def _flatten(obj: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in obj.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(val, dict):
            out.update(_flatten(val, full_key))
        else:
            out[full_key] = val
    return out


def _visual_width(text: str) -> float:
    total = 0.0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff" or "\uac00" <= ch <= "\ud7af":
            total += 1.75
        elif ch.isspace():
            total += 0.5
        elif ch.isupper():
            total += 1.15
        else:
            total += 1.0
    return total


def _extract_tokens(text: str) -> dict[str, list[str]]:
    double_braces = sorted(re.findall(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}", text))
    # Remove double-brace occurrences before scanning single braces
    stripped = re.sub(r"\{\{\s*[A-Za-z0-9_.-]+\s*\}\}", "", text)
    single_braces = sorted(re.findall(r"\{([A-Za-z0-9_.-]+)\}", stripped))
    printf_tokens = sorted(re.findall(r"%(?:\d+\$)?[sdifux]", stripped))
    tags = sorted(re.findall(r"</?([A-Za-z][A-Za-z0-9-]*)(?:\s[^>]*)?>", text))
    return {
        "double_brace": double_braces,
        "single_brace": single_braces,
        "printf": printf_tokens,
        "tags": tags,
    }


def diff_locale_keys(
    base: dict[str, Any],
    targets: dict[str, dict[str, Any]],
    base_locale: str = "en",
) -> dict[str, Any]:
    """Compare base locale tree against target locale trees."""
    if not isinstance(base, dict) or not isinstance(targets, dict) or not targets:
        raise ValueError("base must be an object and targets must be a non-empty object")
    base_flat = _flatten(base)
    base_keys = set(base_flat.keys())
    reports: dict[str, dict[str, Any]] = {}
    all_aligned = True

    for locale, tree in targets.items():
        if not isinstance(tree, dict):
            raise ValueError(f"Target locale '{locale}' must be an object")
        t_flat = _flatten(tree)
        t_keys = set(t_flat.keys())
        missing = sorted(base_keys - t_keys)
        orphan = sorted(t_keys - base_keys)
        empty = sorted(k for k in (base_keys & t_keys) if isinstance(t_flat[k], str) and not t_flat[k].strip())
        untranslated = sorted(
            k for k in (base_keys & t_keys)
            if isinstance(base_flat[k], str)
            and isinstance(t_flat[k], str)
            and t_flat[k].strip() == base_flat[k].strip()
            and len(base_flat[k].strip()) >= 4
            and re.search(r"[A-Za-z]{3,}", base_flat[k])
            and locale.split("-")[0].lower() != base_locale.split("-")[0].lower()
        )
        translated_count = len(base_keys) - len(missing) - len(empty)
        coverage = round((translated_count / len(base_keys)) * 100.0, 2) if base_keys else 100.0
        if missing or empty:
            all_aligned = False
        reports[locale] = {
            "total_base_keys": len(base_keys),
            "target_keys": len(t_keys),
            "coverage_pct": coverage,
            "missing_keys": missing,
            "orphan_keys": orphan,
            "empty_values": empty,
            "possible_untranslated": untranslated,
        }

    return {
        "base_locale": base_locale,
        "all_aligned": all_aligned,
        "locales": reports,
    }


def check_placeholder_parity(base: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """Verify interpolation placeholders and inline HTML tags match between base and target."""
    if not isinstance(base, dict) or not isinstance(target, dict):
        raise ValueError("base and target must be objects")
    base_flat = _flatten(base)
    target_flat = _flatten(target)
    mismatches: list[dict[str, Any]] = []

    for key in sorted(set(base_flat.keys()) & set(target_flat.keys())):
        b_val = base_flat[key]
        t_val = target_flat[key]
        if not (isinstance(b_val, str) and isinstance(t_val, str)):
            continue
        b_tok = _extract_tokens(b_val)
        t_tok = _extract_tokens(t_val)
        if b_tok != t_tok:
            diffs: dict[str, dict[str, list[str]]] = {}
            for kind in b_tok:
                if b_tok[kind] != t_tok[kind]:
                    diffs[kind] = {"base": b_tok[kind], "target": t_tok[kind]}
            mismatches.append(
                {
                    "key": key,
                    "differences": diffs,
                    "base_text": b_val,
                    "target_text": t_val,
                }
            )

    return {
        "checked_keys": len(set(base_flat.keys()) & set(target_flat.keys())),
        "valid": len(mismatches) == 0,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }


def audit_expansion_risk(
    base: dict[str, Any],
    targets: dict[str, dict[str, Any]],
    threshold_ratio: float = 1.35,
) -> dict[str, Any]:
    """Evaluate observed and projected horizontal UI expansion risk."""
    if not isinstance(base, dict) or not isinstance(targets, dict):
        raise ValueError("base and targets must be objects")
    base_flat = _flatten(base)
    flagged: list[dict[str, Any]] = []
    locale_summary: dict[str, dict[str, Any]] = {}

    for locale, tree in targets.items():
        if not isinstance(tree, dict):
            raise ValueError(f"Target locale '{locale}' must be an object")
        t_flat = _flatten(tree)
        ratios: list[float] = []
        risky_for_locale = 0
        for key in sorted(set(base_flat.keys()) & set(t_flat.keys())):
            bv = base_flat[key]
            tv = t_flat[key]
            if not (isinstance(bv, str) and isinstance(tv, str)):
                continue
            bw = _visual_width(bv.strip())
            tw = _visual_width(tv.strip())
            if bw <= 0:
                continue
            ratio = round(tw / bw, 2)
            ratios.append(ratio)
            # Short labels (<=16 visual width) are extra sensitive to overflow
            eff_threshold = threshold_ratio if bw > 16 else min(threshold_ratio, 1.30)
            if ratio > eff_threshold:
                risky_for_locale += 1
                flagged.append(
                    {
                        "locale": locale,
                        "key": key,
                        "base_width": round(bw, 1),
                        "target_width": round(tw, 1),
                        "expansion_ratio": ratio,
                        "short_control_risk": bw <= 16,
                        "base_text": bv,
                        "target_text": tv,
                    }
                )
        lang_code = locale.split("-")[0].lower()
        locale_summary[locale] = {
            "checked_keys": len(ratios),
            "avg_ratio": round(sum(ratios) / len(ratios), 2) if ratios else 1.0,
            "max_ratio": round(max(ratios), 2) if ratios else 1.0,
            "projected_benchmark_ratio": _PROJECTED_EXPANSION.get(lang_code, 1.15),
            "flagged_count": risky_for_locale,
        }

    return {
        "threshold_ratio": threshold_ratio,
        "flagged_count": len(flagged),
        "has_risk": len(flagged) > 0,
        "locales": locale_summary,
        "flagged_items": flagged,
    }


def check_plural_coverage(locale: str, bundle: dict[str, Any]) -> dict[str, Any]:
    """Validate pluralized key groups against target locale CLDR plural categories."""
    if not isinstance(locale, str) or not locale.strip():
        raise ValueError("locale must be a non-empty string")
    if not isinstance(bundle, dict):
        raise ValueError("bundle must be an object")

    lang = locale.split("-")[0].lower()
    required_cats = set(_CLDR_PLURALS.get(lang, ("one", "other")))
    flat = _flatten(bundle)

    groups: dict[str, set[str]] = {}
    for key in flat:
        if "." in key:
            parent, leaf = key.rsplit(".", 1)
            if leaf in _PLURAL_CATEGORIES:
                groups.setdefault(parent, set()).add(leaf)
                continue
        if "_" in key:
            parent, leaf = key.rsplit("_", 1)
            if leaf in _PLURAL_CATEGORIES:
                groups.setdefault(parent, set()).add(leaf)

    gaps: list[dict[str, Any]] = []
    for group_key, present in sorted(groups.items()):
        missing = sorted(required_cats - present)
        if missing:
            gaps.append(
                {
                    "group": group_key,
                    "present": sorted(present),
                    "missing": missing,
                }
            )

    return {
        "locale": locale,
        "required_categories": sorted(required_cats),
        "plural_groups_checked": len(groups),
        "valid": len(gaps) == 0,
        "gaps": gaps,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-microcopy-i18n-qa."""
    args = arguments or {}
    if name == "diff_locale_keys":
        if "base" not in args or "targets" not in args:
            raise ValueError("Missing required arguments: base, targets")
        return diff_locale_keys(
            args["base"],
            args["targets"],
            base_locale=str(args.get("base_locale", "en")),
        )
    if name == "check_placeholder_parity":
        if "base" not in args or "target" not in args:
            raise ValueError("Missing required arguments: base, target")
        return check_placeholder_parity(args["base"], args["target"])
    if name == "audit_expansion_risk":
        if "base" not in args or "targets" not in args:
            raise ValueError("Missing required arguments: base, targets")
        return audit_expansion_risk(
            args["base"],
            args["targets"],
            threshold_ratio=float(args.get("threshold_ratio", 1.35)),
        )
    if name == "check_plural_coverage":
        if "locale" not in args or "bundle" not in args:
            raise ValueError("Missing required arguments: locale, bundle")
        return check_plural_coverage(str(args["locale"]), args["bundle"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UI i18n Key Parity & Expansion QA Auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
