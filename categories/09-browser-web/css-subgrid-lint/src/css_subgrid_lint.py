"""Offline modern CSS feature-compatibility and @supports progressive-enhancement linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-subgrid-lint"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_SUPPORTS_HEADER_RE = re.compile(r"@supports\s+([^{]+?)\s*\{", re.IGNORECASE)

_FEATURE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "subgrid",
        "name": "CSS Subgrid",
        "pattern": re.compile(r"grid-template-(?:columns|rows)\s*:\s*[^;]*\bsubgrid\b", re.IGNORECASE),
        "risk_modern": "low",
        "risk_conservative": "high",
        "supports_query": "(grid-template-columns: subgrid)",
        "fallback_hint": "Provide explicit repeat() grid tracks before subgrid or wrap in @supports.",
        "fallback_prop": "grid-template-columns",
    },
    {
        "id": "has_selector",
        "name": ":has() Relational Selector",
        "pattern": re.compile(r":has\s*\(", re.IGNORECASE),
        "risk_modern": "low",
        "risk_conservative": "high",
        "supports_query": "selector(:has(*))",
        "fallback_hint": "Guard progressive enhancements with @supports selector(:has(*)) or add state classes.",
        "fallback_prop": None,
    },
    {
        "id": "container_queries",
        "name": "CSS Container Queries",
        "pattern": re.compile(r"@container\b|container-type\s*:", re.IGNORECASE),
        "risk_modern": "low",
        "risk_conservative": "medium",
        "supports_query": "(container-type: inline-size)",
        "fallback_hint": "Provide a @media query baseline before @container rules.",
        "fallback_prop": None,
    },
    {
        "id": "cascade_layers",
        "name": "CSS Cascade Layers (@layer)",
        "pattern": re.compile(r"@layer\b", re.IGNORECASE),
        "risk_modern": "low",
        "risk_conservative": "medium",
        "supports_query": None,
        "fallback_hint": "Avoid relying solely on @layer for legacy engines without unlayered specificity checks.",
        "fallback_prop": None,
    },
    {
        "id": "dynamic_viewport_units",
        "name": "Dynamic Viewport Units (dvh/svh/lvh)",
        "pattern": re.compile(r"\b\d+(?:\.\d+)?(?:d|s|l)v(?:h|w|i|b|min|max)\b", re.IGNORECASE),
        "risk_modern": "low",
        "risk_conservative": "medium",
        "supports_query": "(height: 100dvh)",
        "fallback_hint": "Declare a 100vh fallback line immediately before 100dvh/100svh.",
        "fallback_prop": "vh_fallback",
    },
    {
        "id": "modern_color_fn",
        "name": "Modern Color Spaces (oklch/oklab/color-mix)",
        "pattern": re.compile(r"\b(?:oklch|oklab|color-mix)\s*\(", re.IGNORECASE),
        "risk_modern": "medium",
        "risk_conservative": "high",
        "supports_query": "(color: oklch(0.5 0.1 200))",
        "fallback_hint": "Declare a hex/rgb fallback immediately before oklch()/color-mix().",
        "fallback_prop": "color_fallback",
    },
    {
        "id": "text_wrap_balance",
        "name": "text-wrap: balance/pretty",
        "pattern": re.compile(r"text-wrap\s*:\s*(?:balance|pretty)\b", re.IGNORECASE),
        "risk_modern": "low",
        "risk_conservative": "low",
        "supports_query": "(text-wrap: balance)",
        "fallback_hint": "Safe progressive enhancement; browsers ignore unknown values gracefully.",
        "fallback_prop": None,
    },
    {
        "id": "starting_style",
        "name": "@starting-style Entry Transitions",
        "pattern": re.compile(r"@starting-style\b", re.IGNORECASE),
        "risk_modern": "medium",
        "risk_conservative": "high",
        "supports_query": None,
        "fallback_hint": "Ensure elements remain readable at resting styles without entry transition support.",
        "fallback_prop": None,
    },
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_modern_features",
        "description": "Detect modern CSS features (subgrid, :has(), container queries, @layer, dvh/svh, oklch) in CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_supports_coverage",
        "description": "Audit @supports guard and fallback-declaration coverage for detected modern CSS features.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "suggest_fallbacks",
        "description": "Generate @supports and baseline fallback CSS snippets for unguarded modern features.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "list_feature_catalog",
        "description": "Return the built-in modern CSS feature catalog and baseline risk ratings.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "subgrid_lint_summary",
        "description": "Combine feature detection, @supports coverage audit, and fallback suggestions into one report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["css"],
        },
    },
]


def _extract_supports_spans(css: str) -> list[tuple[int, int, str]]:
    spans: list[tuple[int, int, str]] = []
    for match in _SUPPORTS_HEADER_RE.finditer(css):
        cond = match.group(1).strip()
        depth = 1
        idx = match.end()
        while idx < len(css) and depth > 0:
            ch = css[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        spans.append((match.start(), idx, cond))
    return spans


def _has_inline_fallback(css: str, feat_id: str) -> bool:
    if feat_id == "dynamic_viewport_units":
        return bool(re.search(r"\b\d+(?:\.\d+)?vh\b", css, re.IGNORECASE))
    if feat_id == "modern_color_fn":
        return bool(re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(", css))
    return False


def _detect_features(css: str) -> tuple[list[dict[str, Any]], list[str]]:
    cleaned = _COMMENT_RE.sub("", css)
    spans = _extract_supports_spans(cleaned)
    detected: list[dict[str, Any]] = []

    for feat in _FEATURE_CATALOG:
        matches = list(feat["pattern"].finditer(cleaned))
        if not matches:
            continue
        guarded_hits = 0
        lines: list[int] = []
        for m in matches:
            lines.append(cleaned.count("\n", 0, m.start()) + 1)
            if any(start <= m.start() < end for start, end, _ in spans):
                guarded_hits += 1
        fallback_present = _has_inline_fallback(cleaned, feat["id"])
        detected.append(
            {
                "id": feat["id"],
                "name": feat["name"],
                "occurrences": len(matches),
                "lines": lines,
                "guarded_by_supports": guarded_hits == len(matches),
                "partially_guarded": 0 < guarded_hits < len(matches),
                "has_fallback": fallback_present or guarded_hits == len(matches),
                "risk_modern": feat["risk_modern"],
                "risk_conservative": feat["risk_conservative"],
                "supports_query": feat["supports_query"],
                "fallback_hint": feat["fallback_hint"],
            }
        )
    return detected, [s[2] for s in spans]


def _detect_modern_features(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    features, supports_queries = _detect_features(css)
    return {
        "feature_count": len(features),
        "supports_block_count": len(supports_queries),
        "supports_queries": supports_queries,
        "features": features,
    }


def _audit_supports_coverage(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    target = str(args.get("target", "conservative")).strip().lower()
    if target not in {"modern", "conservative"}:
        raise ValueError("target must be 'modern' or 'conservative'")
    features, supports_queries = _detect_features(css)

    findings: list[dict[str, Any]] = []
    penalty = 0
    guarded_count = 0
    for f in features:
        risk = f["risk_conservative"] if target == "conservative" else f["risk_modern"]
        if f["has_fallback"]:
            guarded_count += 1
            continue
        if risk in {"high", "medium"}:
            findings.append(
                {
                    "code": "unguarded_modern_feature",
                    "severity": risk,
                    "feature": f["id"],
                    "lines": f["lines"],
                    "message": f"{f['name']} is used without @supports or baseline fallback. {f['fallback_hint']}",
                }
            )
            penalty += 18 if risk == "high" else 10
        else:
            findings.append(
                {
                    "code": "optional_enhancement_unguarded",
                    "severity": "info",
                    "feature": f["id"],
                    "lines": f["lines"],
                    "message": f"{f['name']} has no @supports guard (low risk for target='{target}').",
                }
            )

    ratio = round(guarded_count / len(features), 3) if features else 1.0
    return {
        "target": target,
        "feature_count": len(features),
        "guarded_count": guarded_count,
        "supports_block_count": len(supports_queries),
        "coverage_ratio": ratio,
        "score": max(0, 100 - penalty),
        "findings": findings,
    }


def _suggest_fallbacks(args: dict[str, Any]) -> dict[str, Any]:
    audit = _audit_supports_coverage(args)
    by_id = {f["id"]: f for f in _FEATURE_CATALOG}
    suggestions: list[dict[str, str]] = []
    for finding in audit["findings"]:
        if finding["code"] != "unguarded_modern_feature":
            continue
        meta = by_id[finding["feature"]]
        snippet = (
            f"@supports {meta['supports_query']} {{\n  /* move {meta['id']} rules here */\n}}"
            if meta["supports_query"]
            else f"/* {meta['fallback_hint']} */"
        )
        suggestions.append(
            {
                "feature": meta["id"],
                "hint": meta["fallback_hint"],
                "snippet": snippet,
            }
        )
    return {
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def _list_feature_catalog(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "feature_count": len(_FEATURE_CATALOG),
        "features": [
            {
                "id": f["id"],
                "name": f["name"],
                "risk_modern": f["risk_modern"],
                "risk_conservative": f["risk_conservative"],
                "supports_query": f["supports_query"],
            }
            for f in _FEATURE_CATALOG
        ],
    }


def _subgrid_lint_summary(args: dict[str, Any]) -> dict[str, Any]:
    detected = _detect_modern_features(args)
    audit = _audit_supports_coverage(args)
    sugg = _suggest_fallbacks(args)
    return {
        "target": audit["target"],
        "score": audit["score"],
        "coverage_ratio": audit["coverage_ratio"],
        "feature_count": detected["feature_count"],
        "supports_block_count": detected["supports_block_count"],
        "audit": audit,
        "suggestions": sugg["suggestions"],
    }


_HANDLERS = {
    "detect_modern_features": _detect_modern_features,
    "audit_supports_coverage": _audit_supports_coverage,
    "suggest_fallbacks": _suggest_fallbacks,
    "list_feature_catalog": _list_feature_catalog,
    "subgrid_lint_summary": _subgrid_lint_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline modern CSS feature and @supports linter.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
