"""Pure-stdlib multilingual prompt-pack consistency auditor."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-locale-qa"

_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}|(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})|\$([A-Za-z_][A-Za-z0-9_]*)"
)
_CJK_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
_LATIN_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[^\s\w]")

_PROHIBIT_LEXICON: dict[str, tuple[str, ...]] = {
    "en": ("never", "do not", "don't", "must not", "forbid", "forbidden", "refuse", "no fabrication"),
    "zh": ("禁止", "严禁", "不得", "不要", "切勿", "拒绝", "绝不"),
    "ja": ("禁止", "しないで", "ならない", "拒否", "絶対に"),
    "es": ("nunca", "no debes", "prohibido", "no ", "rechaza", "jamás"),
    "de": ("niemals", "nicht", "verboten", "darf nicht", "ablehnen"),
}

_REQUIRE_LEXICON: dict[str, tuple[str, ...]] = {
    "en": ("must", "always", "required", "ensure", "strictly", "output only"),
    "zh": ("必须", "务必", "始终", "严格", "确保", "仅输出"),
    "ja": ("必ず", "必須", "常に", "厳格", "のみ出力"),
    "es": ("debe", "siempre", "obligatorio", "asegura", "estrictamente"),
    "de": ("muss", "immer", "erforderlich", "sicherstellen", "strikt"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_prompt_pack",
        "description": "Audit a multilingual {locale: prompt} pack for parity, polarity drift, leaks, and expansion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {"type": "object"},
                "base_locale": {"type": "string"},
                "forbidden_terms": {"type": "array", "items": {"type": "string"}},
                "max_expansion_ratio": {"type": "number"},
            },
            "required": ["pack"],
        },
    },
    {
        "name": "check_placeholder_parity",
        "description": "Compare {var}, {{var}}, and $var placeholder sets across locale variants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {"type": "object"},
                "base_locale": {"type": "string"},
            },
            "required": ["pack"],
        },
    },
    {
        "name": "check_constraint_polarity",
        "description": "Compare prohibition and mandatory directive counts across EN/ZH/JA/ES/DE prompts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {"type": "object"},
                "base_locale": {"type": "string"},
            },
            "required": ["pack"],
        },
    },
    {
        "name": "estimate_locale_expansion",
        "description": "Estimate heuristic token counts and expansion ratios relative to the base locale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {"type": "object"},
                "base_locale": {"type": "string"},
                "max_expansion_ratio": {"type": "number"},
            },
            "required": ["pack"],
        },
    },
]


def _lang_code(locale: str) -> str:
    return str(locale).strip().lower().split("-", 1)[0].split("_", 1)[0]


def _validate_pack(pack: Any, base_locale: str | None) -> tuple[dict[str, str], str]:
    if not isinstance(pack, dict) or not pack:
        raise ValueError("pack must be a non-empty object mapping locale to prompt text")
    clean = {str(k): str(v) for k, v in pack.items()}
    base = base_locale if base_locale is not None else ("en" if "en" in clean else next(iter(clean.keys())))
    if base not in clean:
        raise ValueError(f"base_locale '{base}' not present in pack")
    return clean, base


def _extract_placeholders(text: str) -> set[str]:
    return {m.group(1) or m.group(2) or m.group(3) for m in _PLACEHOLDER_RE.finditer(text)}


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    cjk_chars = len(_CJK_RE.findall(text))
    no_cjk = _CJK_RE.sub(" ", text)
    latin_chunks = len(_LATIN_TOKEN_RE.findall(no_cjk))
    return max(1, math.ceil(cjk_chars * 1.15 + latin_chunks * 0.85))


def check_placeholder_parity(pack: dict[str, str], base_locale: str | None = None) -> dict[str, Any]:
    """Compare placeholder sets across all locales against base_locale."""
    clean, base = _validate_pack(pack, base_locale)
    base_vars = _extract_placeholders(clean[base])
    mismatches: list[dict[str, Any]] = []
    per_locale: dict[str, list[str]] = {}

    for loc, text in sorted(clean.items()):
        cur = _extract_placeholders(text)
        per_locale[loc] = sorted(cur)
        if loc == base:
            continue
        missing = sorted(base_vars - cur)
        extra = sorted(cur - base_vars)
        if missing or extra:
            mismatches.append({"locale": loc, "missing": missing, "extra": extra})

    return {
        "base_locale": base,
        "base_placeholders": sorted(base_vars),
        "all_aligned": len(mismatches) == 0,
        "mismatches": mismatches,
        "per_locale": per_locale,
    }


def _count_cues(text: str, lang: str, lexicon: dict[str, tuple[str, ...]]) -> int:
    low = text.lower()
    terms = lexicon.get(lang, lexicon["en"])
    return sum(low.count(t) for t in terms)


def check_constraint_polarity(pack: dict[str, str], base_locale: str | None = None) -> dict[str, Any]:
    """Compare prohibition and requirement directive counts across locales."""
    clean, base = _validate_pack(pack, base_locale)
    base_lang = _lang_code(base)
    base_prohib = _count_cues(clean[base], base_lang, _PROHIBIT_LEXICON)
    base_req = _count_cues(clean[base], base_lang, _REQUIRE_LEXICON)

    per_locale: dict[str, dict[str, int]] = {}
    drifts: list[dict[str, Any]] = []
    for loc, text in sorted(clean.items()):
        lang = _lang_code(loc)
        prohib = _count_cues(text, lang, _PROHIBIT_LEXICON)
        req = _count_cues(text, lang, _REQUIRE_LEXICON)
        per_locale[loc] = {"prohibitions": prohib, "requirements": req}
        if loc == base:
            continue
        if base_prohib > 0 and prohib == 0:
            drifts.append({"locale": loc, "code": "dropped_prohibition", "detail": f"Base has {base_prohib} prohibition cue(s), '{loc}' has 0."})
        if base_req > 0 and req == 0:
            drifts.append({"locale": loc, "code": "dropped_requirement", "detail": f"Base has {base_req} requirement cue(s), '{loc}' has 0."})
        if base_prohib == 0 and prohib > 0:
            drifts.append({"locale": loc, "code": "added_prohibition", "detail": f"Base has 0 prohibition cues, '{loc}' added {prohib}."})

    return {
        "base_locale": base,
        "polarity_aligned": len(drifts) == 0,
        "per_locale": per_locale,
        "drifts": drifts,
    }


def estimate_locale_expansion(
    pack: dict[str, str],
    base_locale: str | None = None,
    max_expansion_ratio: float = 1.6,
) -> dict[str, Any]:
    """Estimate token counts and expansion ratios relative to base_locale."""
    if max_expansion_ratio <= 1.0:
        raise ValueError("max_expansion_ratio must be > 1.0")
    clean, base = _validate_pack(pack, base_locale)
    base_tok = max(1, _est_tokens(clean[base]))
    metrics: dict[str, dict[str, Any]] = {}
    exceeded: list[str] = []

    for loc, text in sorted(clean.items()):
        tok = _est_tokens(text)
        ratio = round(tok / base_tok, 3)
        over = ratio > max_expansion_ratio
        if over:
            exceeded.append(loc)
        metrics[loc] = {"estimated_tokens": tok, "expansion_ratio": ratio, "exceeds_cap": over}

    return {
        "base_locale": base,
        "base_tokens": base_tok,
        "max_expansion_ratio": max_expansion_ratio,
        "exceeded_locales": exceeded,
        "metrics": metrics,
    }


def audit_prompt_pack(
    pack: dict[str, str],
    base_locale: str | None = None,
    forbidden_terms: list[str] | None = None,
    max_expansion_ratio: float = 1.6,
) -> dict[str, Any]:
    """Run full multilingual consistency QA across a prompt pack."""
    clean, base = _validate_pack(pack, base_locale)
    parity = check_placeholder_parity(clean, base_locale=base)
    polarity = check_constraint_polarity(clean, base_locale=base)
    expansion = estimate_locale_expansion(clean, base_locale=base, max_expansion_ratio=max_expansion_ratio)

    issues: list[dict[str, str]] = []
    for mm in parity["mismatches"]:
        issues.append({"severity": "error", "locale": mm["locale"], "code": "placeholder_mismatch", "message": f"missing={mm['missing']}, extra={mm['extra']}"})
    for dr in polarity["drifts"]:
        issues.append({"severity": "warning", "locale": dr["locale"], "code": dr["code"], "message": dr["detail"]})
    for loc in expansion["exceeded_locales"]:
        issues.append({"severity": "warning", "locale": loc, "code": "token_expansion", "message": f"ratio={expansion['metrics'][loc]['expansion_ratio']} > {max_expansion_ratio}"})

    leaks: list[dict[str, str]] = []
    if isinstance(forbidden_terms, list) and forbidden_terms:
        for loc, text in sorted(clean.items()):
            low = text.lower()
            for term in forbidden_terms:
                ts = str(term)
                if ts and ts.lower() in low:
                    leaks.append({"locale": loc, "term": ts})
                    issues.append({"severity": "error", "locale": loc, "code": "forbidden_term_leak", "message": f"Found forbidden term '{ts}'."})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    verdict = "fail" if err_count > 0 else ("warn" if issues else "pass")
    return {
        "verdict": verdict,
        "base_locale": base,
        "locale_count": len(clean),
        "parity": parity,
        "polarity": polarity,
        "expansion": expansion,
        "forbidden_leaks": leaks,
        "error_count": err_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_prompt_pack":
            result = audit_prompt_pack(
                pack=args["pack"],
                base_locale=args.get("base_locale"),
                forbidden_terms=args.get("forbidden_terms"),
                max_expansion_ratio=float(args.get("max_expansion_ratio", 1.6)),
            )
        elif tool_name == "check_placeholder_parity":
            result = check_placeholder_parity(args["pack"], base_locale=args.get("base_locale"))
        elif tool_name == "check_constraint_polarity":
            result = check_constraint_polarity(args["pack"], base_locale=args.get("base_locale"))
        elif tool_name == "estimate_locale_expansion":
            result = estimate_locale_expansion(
                pack=args["pack"],
                base_locale=args.get("base_locale"),
                max_expansion_ratio=float(args.get("max_expansion_ratio", 1.6)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multilingual prompt-pack consistency auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
