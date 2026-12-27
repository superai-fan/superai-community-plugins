"""Pure-stdlib CSS user-preference media query auditor (motion, contrast, dark, forced-colors)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-media-audit"

_SNIPPETS: dict[str, str] = {
    "color_scheme": (
        "@media (prefers-color-scheme: dark) {\n"
        "  :root {\n"
        "    color-scheme: dark;\n"
        "    --bg: #0f172a;\n"
        "    --fg: #e2e8f0;\n"
        "    --border: #475569;\n"
        "  }\n"
        "}"
    ),
    "reduced_motion": (
        "@media (prefers-reduced-motion: reduce) {\n"
        "  *, *::before, *::after {\n"
        "    animation-duration: 0.01ms !important;\n"
        "    animation-iteration-count: 1 !important;\n"
        "    transition-duration: 0.01ms !important;\n"
        "    scroll-behavior: auto !important;\n"
        "  }\n"
        "}"
    ),
    "contrast": (
        "@media (prefers-contrast: more) {\n"
        "  :root {\n"
        "    --border: currentColor;\n"
        "  }\n"
        "  a { text-decoration-thickness: 2px; }\n"
        "  button, input { border-width: 2px; }\n"
        "}"
    ),
    "forced_colors": (
        "@media (forced-colors: active) {\n"
        "  :focus-visible { outline: 2px solid Highlight; outline-offset: 2px; }\n"
        "  .card, button { border: 1px solid ButtonText; }\n"
        "}"
    ),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_preference_media",
        "description": "Audit CSS for prefers-color-scheme, prefers-reduced-motion, prefers-contrast, and forced-colors coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "extract_media_queries",
        "description": "Extract and classify all @media blocks in a CSS stylesheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "check_motion_guards",
        "description": "Inspect animation/transition declarations and verify reduced-motion protection exists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "generate_media_snippets",
        "description": "Generate accessible boilerplate CSS snippets for missing user-preference media queries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _classify_media(query: str) -> str:
    low = query.lower()
    if "prefers-reduced-motion" in low:
        return "reduced_motion"
    if "prefers-color-scheme" in low:
        return "color_scheme"
    if "prefers-contrast" in low:
        return "contrast"
    if "forced-colors" in low:
        return "forced_colors"
    if "print" in low:
        return "print"
    if "min-width" in low or "max-width" in low or "width" in low:
        return "responsive"
    return "other"


def _extract_media_blocks(css: str) -> list[dict[str, str]]:
    cleaned = _strip_comments(css)
    blocks: list[dict[str, str]] = []
    n = len(cleaned)
    idx = 0
    while idx < n:
        pos = cleaned.lower().find("@media", idx)
        if pos == -1:
            break
        brace_open = cleaned.find("{", pos)
        if brace_open == -1:
            raise ValueError("Malformed @media rule missing '{'.")
        header = re.sub(r"\s+", " ", cleaned[pos:brace_open]).strip()
        depth = 1
        cur = brace_open + 1
        while cur < n and depth > 0:
            if cleaned[cur] == "{":
                depth += 1
            elif cleaned[cur] == "}":
                depth -= 1
            cur += 1
        if depth != 0:
            raise ValueError("Unbalanced braces inside @media block.")
        body = cleaned[brace_open + 1 : cur - 1].strip()
        blocks.append({
            "query": header,
            "category": _classify_media(header),
            "body": body,
        })
        idx = cur
    return blocks


def extract_media_queries(css: str) -> dict[str, Any]:
    """Parse and group all @media blocks in a stylesheet."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    blocks = _extract_media_blocks(css)
    by_cat: dict[str, int] = {}
    for blk in blocks:
        by_cat[blk["category"]] = by_cat.get(blk["category"], 0) + 1
    return {
        "total_media_blocks": len(blocks),
        "category_counts": by_cat,
        "blocks": [{"query": b["query"], "category": b["category"]} for b in blocks],
    }


def check_motion_guards(css: str) -> dict[str, Any]:
    """Check whether CSS animations and transitions are paired with prefers-reduced-motion: reduce."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    cleaned = _strip_comments(css)
    blocks = _extract_media_blocks(cleaned)
    motion_props = re.findall(r"\b(animation(?:-name|-duration)?|transition(?:-property|-duration)?)\s*[:]", cleaned, flags=re.IGNORECASE)
    keyframes_count = len(re.findall(r"@keyframes\b", cleaned, flags=re.IGNORECASE))
    has_reduce_block = any(
        b["category"] == "reduced_motion" and "reduce" in b["query"].lower()
        for b in blocks
    )
    resets_motion = False
    for blk in blocks:
        if blk["category"] == "reduced_motion" and "reduce" in blk["query"].lower():
            body_low = blk["body"].lower()
            if (
                "animation: none" in body_low
                or "animation-duration" in body_low
                or "transition: none" in body_low
                or "transition-duration" in body_low
            ):
                resets_motion = True
    has_motion = bool(motion_props) or keyframes_count > 0
    guarded = (not has_motion) or (has_reduce_block and resets_motion)
    return {
        "has_motion": has_motion,
        "motion_declaration_count": len(motion_props),
        "keyframes_count": keyframes_count,
        "has_reduced_motion_block": has_reduce_block,
        "resets_motion": resets_motion,
        "guarded": guarded,
    }


def generate_media_snippets(include: list[str] | None = None) -> dict[str, Any]:
    """Return copy-pasteable CSS snippets for requested preference media categories."""
    keys = list(include) if include is not None else list(_SNIPPETS.keys())
    if not keys:
        raise ValueError("include must be a non-empty list.")
    selected: dict[str, str] = {}
    for key in keys:
        norm = str(key).strip().lower()
        if norm not in _SNIPPETS:
            raise ValueError(f"Unknown snippet key {key!r}; choose from {sorted(_SNIPPETS)}.")
        selected[norm] = _SNIPPETS[norm]
    return {
        "count": len(selected),
        "snippets": selected,
        "css": "\n\n".join(selected.values()),
    }


def audit_preference_media(css: str) -> dict[str, Any]:
    """Score CSS coverage of user-preference media queries and report actionable findings."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    extracted = extract_media_queries(css)
    counts = extracted["category_counts"]
    motion = check_motion_guards(css)

    coverage = {
        "color_scheme": counts.get("color_scheme", 0) > 0,
        "reduced_motion": counts.get("reduced_motion", 0) > 0,
        "contrast": counts.get("contrast", 0) > 0,
        "forced_colors": counts.get("forced_colors", 0) > 0,
    }
    findings: list[dict[str, str]] = []
    if motion["has_motion"] and not motion["guarded"]:
        findings.append({
            "severity": "error",
            "code": "unguarded_motion",
            "message": (
                f"Found {motion['motion_declaration_count']} animation/transition declaration(s) "
                "without an effective @media (prefers-reduced-motion: reduce) guard."
            ),
        })
    elif not coverage["reduced_motion"]:
        findings.append({
            "severity": "info",
            "code": "missing_reduced_motion",
            "message": "Consider adding @media (prefers-reduced-motion: reduce) for future motion safety.",
        })

    if not coverage["color_scheme"]:
        findings.append({
            "severity": "warning",
            "code": "missing_color_scheme_media",
            "message": "Missing @media (prefers-color-scheme: dark) theme adaptation.",
        })
    if not coverage["contrast"]:
        findings.append({
            "severity": "warning",
            "code": "missing_prefers_contrast",
            "message": "Missing @media (prefers-contrast: more) contrast enhancement rules.",
        })
    if not coverage["forced_colors"]:
        findings.append({
            "severity": "warning",
            "code": "missing_forced_colors",
            "message": "Missing @media (forced-colors: active) high-contrast system-color fallback.",
        })

    missing_keys = [k for k, ok in coverage.items() if not ok]
    penalties = {"error": 30, "warning": 15, "info": 5}
    score = max(0, 100 - sum(penalties.get(f["severity"], 0) for f in findings))
    summary = {
        "errors": sum(1 for f in findings if f["severity"] == "error"),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        "info": sum(1 for f in findings if f["severity"] == "info"),
    }
    return {
        "plugin_id": PLUGIN_ID,
        "score": score,
        "passed": summary["errors"] == 0,
        "coverage": coverage,
        "motion": motion,
        "missing_categories": missing_keys,
        "summary": summary,
        "findings": findings,
        "suggested_css": generate_media_snippets(missing_keys)["css"] if missing_keys else "",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-media-audit."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_preference_media":
        return audit_preference_media(css=args["css"])
    if name == "extract_media_queries":
        return extract_media_queries(css=args["css"])
    if name == "check_motion_guards":
        return check_motion_guards(css=args["css"])
    if name == "generate_media_snippets":
        return generate_media_snippets(include=args.get("include"))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS preference media query auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
