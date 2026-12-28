"""Message Template i18n — safe {var} interpolation, pluralization, linter & locale fallback."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-msg-template-i18n"

_SAFE_VAR_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PLACEHOLDER_RE = re.compile(r"\{\{?([^{}]*)\}?\}")
_SIMPLE_TOKEN_RE = re.compile(r"\{([^{}]+)\}")
_INLINE_PLURAL_HEADER_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*,\s*plural\s*,(.*)$", re.DOTALL)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_template",
        "description": "Render a localized message template with safe {var} interpolation, plural rules, and BCP-47 fallback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "object"},
                "key": {"type": "string"},
                "locale": {"type": "string"},
                "fallback_locale": {"type": "string", "default": "en"},
                "variables": {"type": "object"},
                "strict": {"type": "boolean", "default": False},
            },
            "required": ["catalog", "key", "locale"],
        },
    },
    {
        "name": "lint_templates",
        "description": "Lint a multi-locale template catalog for missing keys, extra keys, placeholder mismatches, and brace errors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "object"},
                "base_locale": {"type": "string", "default": "en"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "resolve_locale_chain",
        "description": "Normalize a BCP-47 locale tag and resolve the best match from available locales.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preferred": {"type": "string"},
                "available": {"type": "array", "items": {"type": "string"}},
                "fallback_locale": {"type": "string", "default": "en"},
            },
            "required": ["preferred", "available"],
        },
    },
]


def _normalize_bcp47(tag: str) -> str:
    cleaned = tag.strip().replace("_", "-")
    if not cleaned:
        return ""
    parts = [p for p in cleaned.split("-") if p]
    out: list[str] = []
    for i, part in enumerate(parts):
        if i == 0:
            out.append(part.lower())
        elif len(part) == 4 and part.isalpha():
            out.append(part.title())
        elif len(part) == 2 and part.isalpha():
            out.append(part.upper())
        else:
            out.append(part.lower())
    return "-".join(out)


def _expand_candidates(tag: str) -> list[str]:
    norm = _normalize_bcp47(tag)
    if not norm:
        return []
    parts = norm.split("-")
    return ["-".join(parts[:i]) for i in range(len(parts), 0, -1)]


def resolve_locale_chain(
    preferred: str,
    available: list[str],
    *,
    fallback_locale: str = "en",
) -> dict[str, Any]:
    if not isinstance(available, list) or not available:
        raise ValueError("available must be a non-empty list of locale strings")

    norm_map: dict[str, str] = {}
    for loc in available:
        n = _normalize_bcp47(str(loc))
        if n and n.lower() not in norm_map:
            norm_map[n.lower()] = str(loc)

    chain: list[str] = []
    for cand in _expand_candidates(preferred) + _expand_candidates(fallback_locale):
        if cand not in chain:
            chain.append(cand)

    for cand in chain:
        hit = norm_map.get(cand.lower())
        if hit is not None:
            return {
                "preferred": _normalize_bcp47(preferred),
                "resolved": hit,
                "fallback_used": cand.lower() != _normalize_bcp47(preferred).lower(),
                "chain": chain,
            }

    return {
        "preferred": _normalize_bcp47(preferred),
        "resolved": str(available[0]),
        "fallback_used": True,
        "chain": chain,
    }


def _select_plural_category(count: int | float) -> str:
    if count == 0:
        return "zero"
    if count == 1:
        return "one"
    return "other"


def _extract_brace_block(text: str, start_brace_idx: int) -> tuple[str, int]:
    depth = 0
    for idx in range(start_brace_idx, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start_brace_idx + 1 : idx], idx
    raise ValueError("Unbalanced braces in template")


def _parse_plural_branches(body: str) -> dict[str, str]:
    branches: dict[str, str] = {}
    i = 0
    n = len(body)
    while i < n:
        while i < n and body[i].isspace():
            i += 1
        if i >= n:
            break
        key_start = i
        while i < n and not body[i].isspace() and body[i] != "{":
            i += 1
        label = body[key_start:i].strip()
        while i < n and body[i].isspace():
            i += 1
        if i >= n or body[i] != "{":
            raise ValueError(f"Expected '{{' after plural selector {label!r}")
        content, end_idx = _extract_brace_block(body, i)
        branches[label] = content
        i = end_idx + 1
    return branches


def _expand_inline_plurals(text: str, variables: dict[str, Any], missing: list[str]) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch != "{":
            out.append(ch)
            i += 1
            continue
        if i + 1 < n and text[i + 1] == "{":
            out.append("{{")
            i += 2
            continue
        inner, end_idx = _extract_brace_block(text, i)
        pm = _INLINE_PLURAL_HEADER_RE.match(inner)
        if pm:
            var_name = pm.group(1)
            branches = _parse_plural_branches(pm.group(2))
            raw_val = variables.get(var_name)
            if raw_val is None or isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
                missing.append(var_name)
                chosen = branches.get("other", "")
            else:
                cat = _select_plural_category(raw_val)
                chosen = branches.get(f"={int(raw_val)}") if float(raw_val).is_integer() else None
                if chosen is None:
                    chosen = branches.get(cat) or branches.get("other", "")
                chosen = chosen.replace("#", str(raw_val))
            out.append(chosen)
            i = end_idx + 1
        else:
            out.append(text[i : end_idx + 1])
            i = end_idx + 1
    return "".join(out)


def _interpolate_safe(template: str, variables: dict[str, Any]) -> tuple[str, list[str], list[str]]:
    missing: list[str] = []
    rejected: list[str] = []
    expanded = _expand_inline_plurals(template, variables, missing)

    def replace(match: re.Match[str]) -> str:
        token = match.group(1).strip()
        if "|" in token:
            var_part, default_val = token.split("|", 1)
            var_name = var_part.strip()
        else:
            var_name = token
            default_val = None
        if not _SAFE_VAR_NAME_RE.match(var_name):
            rejected.append(token)
            return match.group(0)
        if var_name in variables and variables[var_name] is not None:
            return str(variables[var_name])
        if default_val is not None:
            return default_val
        if var_name not in missing:
            missing.append(var_name)
        return match.group(0)

    rendered = _SIMPLE_TOKEN_RE.sub(replace, expanded)
    return rendered, missing, rejected


def render_template(
    catalog: dict[str, Any],
    key: str,
    locale: str,
    *,
    fallback_locale: str = "en",
    variables: dict[str, Any] | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    if not isinstance(catalog, dict) or not catalog:
        raise ValueError("catalog must be a non-empty object")
    if not key.strip():
        raise ValueError("key must be non-empty")

    vars_map = variables if isinstance(variables, dict) else {}
    available = list(catalog.keys())
    resolution = resolve_locale_chain(locale, available, fallback_locale=fallback_locale)

    ordered_locales: list[str] = []
    norm_to_orig = {_normalize_bcp47(k).lower(): k for k in available}
    for cand in resolution["chain"]:
        orig = norm_to_orig.get(cand.lower())
        if orig and orig not in ordered_locales:
            ordered_locales.append(orig)
    if resolution["resolved"] not in ordered_locales:
        ordered_locales.append(resolution["resolved"])

    entry: Any = None
    locale_used: str | None = None
    for loc in ordered_locales:
        bucket = catalog.get(loc)
        if isinstance(bucket, dict) and key in bucket:
            entry = bucket[key]
            locale_used = loc
            break

    if locale_used is None:
        raise ValueError(f"Template key {key!r} not found in any locale of chain {ordered_locales}")

    if isinstance(entry, dict):
        count_val = vars_map.get("count")
        if isinstance(count_val, (int, float)) and not isinstance(count_val, bool):
            cat = _select_plural_category(count_val)
            raw_template = str(entry.get(cat) or entry.get("other") or "")
        else:
            raw_template = str(entry.get("other") or next(iter(entry.values()), ""))
    elif isinstance(entry, str):
        raw_template = entry
    else:
        raise ValueError(f"Template entry for {locale_used}.{key} must be string or plural object")

    rendered, missing, rejected = _interpolate_safe(raw_template, vars_map)
    if strict and (missing or rejected):
        raise ValueError(f"Strict render failed: missing={missing}, rejected={rejected}")

    return {
        "key": key,
        "requested_locale": locale,
        "locale_used": locale_used,
        "fallback_used": _normalize_bcp47(locale_used).lower() != _normalize_bcp47(locale).lower(),
        "rendered": rendered,
        "missing_vars": missing,
        "rejected_expressions": rejected,
    }


def _extract_placeholders(template: str) -> tuple[set[str], list[str]]:
    vars_found: set[str] = set()
    issues: list[str] = []
    depth = 0
    for ch in template:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                issues.append("Unbalanced closing brace '}'")
                return vars_found, issues
    if depth != 0:
        issues.append("Unbalanced opening brace '{'")
        return vars_found, issues

    i = 0
    while i < len(template):
        if template[i] == "{":
            inner, end_idx = _extract_brace_block(template, i)
            pm = _INLINE_PLURAL_HEADER_RE.match(inner)
            if pm:
                vars_found.add(pm.group(1))
                try:
                    branches = _parse_plural_branches(pm.group(2))
                    for b_text in branches.values():
                        sub_vars, sub_issues = _extract_placeholders(b_text)
                        vars_found.update(sub_vars)
                        issues.extend(sub_issues)
                except ValueError as exc:
                    issues.append(str(exc))
            else:
                token = inner.split("|", 1)[0].strip()
                if not _SAFE_VAR_NAME_RE.match(token):
                    issues.append(f"Unsafe or invalid placeholder expression: {{{inner}}}")
                else:
                    vars_found.add(token)
            i = end_idx + 1
        else:
            i += 1
    return vars_found, issues


def lint_templates(catalog: dict[str, Any], *, base_locale: str = "en") -> dict[str, Any]:
    if not isinstance(catalog, dict) or not catalog:
        raise ValueError("catalog must be a non-empty object")
    if base_locale not in catalog or not isinstance(catalog[base_locale], dict):
        raise ValueError(f"base_locale {base_locale!r} not found in catalog")

    base_map = catalog[base_locale]
    findings: list[dict[str, Any]] = []
    base_vars: dict[str, set[str]] = {}

    for k, val in base_map.items():
        texts = list(val.values()) if isinstance(val, dict) else [str(val)]
        vset: set[str] = set()
        for t in texts:
            if not str(t).strip():
                findings.append({"locale": base_locale, "key": k, "severity": "warning", "rule": "empty_template"})
            found, issues = _extract_placeholders(str(t))
            vset.update(found)
            for msg in issues:
                findings.append({"locale": base_locale, "key": k, "severity": "error", "rule": "syntax", "message": msg})
        base_vars[k] = vset

    for loc, bucket in catalog.items():
        if loc == base_locale:
            continue
        if not isinstance(bucket, dict):
            findings.append({"locale": loc, "key": "*", "severity": "error", "rule": "invalid_locale_bucket"})
            continue
        for k in sorted(set(base_map.keys()) - set(bucket.keys())):
            findings.append({"locale": loc, "key": k, "severity": "error", "rule": "missing_key"})
        for k in sorted(set(bucket.keys()) - set(base_map.keys())):
            findings.append({"locale": loc, "key": k, "severity": "warning", "rule": "extra_key"})
        for k in sorted(set(base_map.keys()).intersection(bucket.keys())):
            val = bucket[k]
            texts = list(val.values()) if isinstance(val, dict) else [str(val)]
            loc_vars: set[str] = set()
            for t in texts:
                if not str(t).strip():
                    findings.append({"locale": loc, "key": k, "severity": "warning", "rule": "empty_template"})
                found, issues = _extract_placeholders(str(t))
                loc_vars.update(found)
                for msg in issues:
                    findings.append({"locale": loc, "key": k, "severity": "error", "rule": "syntax", "message": msg})
            if loc_vars != base_vars[k]:
                findings.append({
                    "locale": loc,
                    "key": k,
                    "severity": "error",
                    "rule": "placeholder_mismatch",
                    "expected": sorted(base_vars[k]),
                    "actual": sorted(loc_vars),
                })

    error_count = sum(1 for f in findings if f["severity"] == "error")
    return {
        "valid": error_count == 0,
        "base_locale": base_locale,
        "locale_count": len(catalog),
        "error_count": error_count,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "render_template":
            return {
                "ok": True,
                "result": render_template(
                    catalog=args["catalog"],
                    key=str(args["key"]),
                    locale=str(args["locale"]),
                    fallback_locale=str(args.get("fallback_locale", "en")),
                    variables=args.get("variables"),
                    strict=bool(args.get("strict", False)),
                ),
            }
        if tool_name == "lint_templates":
            return {
                "ok": True,
                "result": lint_templates(
                    catalog=args["catalog"],
                    base_locale=str(args.get("base_locale", "en")),
                ),
            }
        if tool_name == "resolve_locale_chain":
            return {
                "ok": True,
                "result": resolve_locale_chain(
                    preferred=str(args["preferred"]),
                    available=list(args["available"]),
                    fallback_locale=str(args.get("fallback_locale", "en")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Message Template i18n CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
