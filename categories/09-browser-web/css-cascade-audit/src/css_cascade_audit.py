"""Pure-stdlib CSS cascade, @layer, !important, and specificity debt auditor."""

from __future__ import annotations

import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-cascade-audit"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_LAYER_ORDER_RE = re.compile(r"@layer\s+([^;{]+);", re.IGNORECASE)
_ID_RE = re.compile(r"#[A-Za-z_][A-Za-z0-9_\-]*")
_CLASS_RE = re.compile(r"\.[A-Za-z_][A-Za-z0-9_\-]*")
_ATTR_RE = re.compile(r"\[[^\]]+\]")
_PSEUDO_EL_RE = re.compile(r"::[A-Za-z_\-]+")
_PSEUDO_CL_RE = re.compile(r"(?<!:):[A-Za-z_\-]+")
_TAG_RE = re.compile(r"(?:^|[\s>+~])([a-zA-Z][a-zA-Z0-9\-]*)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_css_layers",
        "description": "Extract @layer order declarations, layer blocks, undeclared layers, and unlayered rule counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_cascade_debt",
        "description": "Audit CSS cascade debt (@layer, !important, ID weight, specificity histogram, and optional HTML inline styles).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "html": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "count_inline_styles",
        "description": "Scan raw HTML for inline style attributes and !important usages via html.parser.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "rank_refactor_targets",
        "description": "Rank CSS selectors by specificity and !important debt for targeted refactoring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "compare_cascade_debt",
        "description": "Compare baseline and candidate CSS cascade debt scores and !important deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_css": {"type": "string"},
                "candidate_css": {"type": "string"},
            },
            "required": ["baseline_css", "candidate_css"],
        },
    },
]


class _InlineStyleParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for k, v in attrs:
            if k and k.lower() == "style" and (v or "").strip():
                val = (v or "").strip()
                self.items.append({
                    "tag": tag.lower(),
                    "style": val[:100],
                    "has_important": "!important" in val.lower(),
                })

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def _read_balanced(text: str, start: int) -> tuple[str, int]:
    depth = 0
    quote: str | None = None
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
        i += 1
    raise ValueError("Unclosed '{' in CSS")


def _estimate_specificity(selector: str) -> tuple[int, int, int]:
    ids = len(_ID_RE.findall(selector))
    classes = len(_CLASS_RE.findall(selector)) + len(_ATTR_RE.findall(selector)) + len(_PSEUDO_CL_RE.findall(selector))
    elements = len(_TAG_RE.findall(selector)) + len(_PSEUDO_EL_RE.findall(selector))
    return (ids, classes, elements)


def _parse_rules(css: str) -> tuple[list[str], list[dict[str, Any]]]:
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    cleaned = _COMMENT_RE.sub("", css)
    layer_order: list[str] = []
    for m in _LAYER_ORDER_RE.findall(cleaned):
        for tok in m.split(","):
            name = tok.strip()
            if name and name not in layer_order:
                layer_order.append(name)

    rules: list[dict[str, Any]] = []

    def _walk(text: str, active_layer: str | None) -> None:
        i = 0
        n = len(text)
        while i < n:
            bo = text.find("{", i)
            if bo == -1:
                break
            prefix = text[i:bo].strip()
            # Drop any preceding statement ending with ';' (such as @layer base, ui;)
            if ";" in prefix:
                prefix = prefix.rsplit(";", 1)[1].strip()
            body, i = _read_balanced(text, bo)
            plow = prefix.lower()
            if plow.startswith("@layer"):
                lname = prefix[6:].strip() or "(anonymous)"
                _walk(body, lname)
            elif plow.startswith("@media") or plow.startswith("@supports"):
                _walk(body, active_layer)
            elif plow.startswith("@"):
                continue
            else:
                imp_count = body.lower().count("!important")
                decls = [s for s in body.split(";") if ":" in s]
                for sel in [s.strip() for s in prefix.split(",") if s.strip()]:
                    sp = _estimate_specificity(sel)
                    rules.append({
                        "selector": sel,
                        "layer": active_layer,
                        "specificity": list(sp),
                        "spec_score": sp[0] * 100 + sp[1] * 10 + sp[2],
                        "decl_count": len(decls),
                        "important_count": imp_count,
                    })

    _walk(cleaned, None)
    return layer_order, rules


def analyze_css_layers(css: str) -> dict[str, Any]:
    """Extract @layer ordering, layer usage, undeclared layers, and unlayered rules."""
    order, rules = _parse_rules(css)
    layer_counts = Counter(r["layer"] for r in rules if r["layer"] is not None)
    unlayered = sum(1 for r in rules if r["layer"] is None)
    undeclared = sorted(k for k in layer_counts if k != "(anonymous)" and k not in order)
    return {
        "declared_order": order,
        "used_layers": dict(sorted(layer_counts.items())),
        "undeclared_layers": undeclared,
        "unlayered_rule_count": unlayered,
        "total_rule_count": len(rules),
    }


def count_inline_styles(html: str) -> dict[str, Any]:
    """Count inline style attributes and !important flags in HTML."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _InlineStyleParser()
    parser.feed(html)
    parser.close()
    imp = sum(1 for i in parser.items if i["has_important"])
    return {
        "inline_style_count": len(parser.items),
        "inline_important_count": imp,
        "samples": parser.items[:15],
    }


def rank_refactor_targets(css: str, limit: int = 10) -> dict[str, Any]:
    """Rank selectors by combined specificity and !important debt."""
    _, rules = _parse_rules(css)
    scored = []
    for r in rules:
        debt = r["spec_score"] + r["important_count"] * 50 + (100 if r["specificity"][0] > 0 else 0)
        scored.append({**r, "debt_score": debt})
    scored.sort(key=lambda x: (-x["debt_score"], x["selector"]))
    return {
        "total_rules": len(scored),
        "top_targets": scored[: max(1, limit)],
    }


def audit_cascade_debt(css: str, html: str | None = None) -> dict[str, Any]:
    """Run full CSS cascade debt audit with weighted 0-100 score and grade."""
    layers = analyze_css_layers(css)
    _, rules = _parse_rules(css)
    important_total = sum(r["important_count"] for r in rules)
    id_rules = sum(1 for r in rules if r["specificity"][0] > 0)
    max_spec = max((r["spec_score"] for r in rules), default=0)
    avg_spec = round(sum(r["spec_score"] for r in rules) / len(rules), 2) if rules else 0.0

    findings: list[dict[str, str]] = []
    if layers["declared_order"] and layers["unlayered_rule_count"] > 0:
        findings.append({"severity": "warning", "code": "unlayered_override_risk", "message": f"{layers['unlayered_rule_count']} unlayered rule(s) beat all @layer declarations"})
    if layers["undeclared_layers"]:
        findings.append({"severity": "info", "code": "undeclared_layers", "message": f"Layers used without upfront order declaration: {layers['undeclared_layers']}"})
    if important_total > 0:
        sev = "error" if important_total >= 5 else "warning"
        findings.append({"severity": sev, "code": "important_usage", "message": f"Found {important_total} '!important' declaration(s)"})
    if id_rules > 0:
        findings.append({"severity": "warning", "code": "id_selector_weight", "message": f"{id_rules} rule(s) use high-specificity ID selectors"})

    inline_info = None
    inline_penalty = 0
    if html is not None:
        inline_info = count_inline_styles(html)
        if inline_info["inline_style_count"] > 0:
            findings.append({"severity": "warning", "code": "inline_styles", "message": f"Found {inline_info['inline_style_count']} inline style attribute(s) in HTML"})
            inline_penalty = min(20, inline_info["inline_style_count"] * 4)

    penalty = (
        min(35, important_total * 7)
        + min(25, id_rules * 8)
        + inline_penalty
        + (8 if layers["declared_order"] and layers["unlayered_rule_count"] > 0 else 0)
    )
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "rule_count": len(rules),
        "important_total": important_total,
        "id_rule_count": id_rules,
        "avg_specificity": avg_spec,
        "max_specificity": max_spec,
        "layers": layers,
        "inline_styles": inline_info,
        "score": score,
        "grade": grade,
        "findings": findings,
    }


def compare_cascade_debt(baseline_css: str, candidate_css: str) -> dict[str, Any]:
    """Compare baseline and candidate CSS cascade debt scores."""
    b = audit_cascade_debt(baseline_css)
    c = audit_cascade_debt(candidate_css)
    return {
        "score_baseline": b["score"],
        "score_candidate": c["score"],
        "score_delta": c["score"] - b["score"],
        "important_delta": c["important_total"] - b["important_total"],
        "id_rule_delta": c["id_rule_count"] - b["id_rule_count"],
        "verdict": "improved" if c["score"] > b["score"] else "regressed" if c["score"] < b["score"] else "unchanged",
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "analyze_css_layers":
            res = analyze_css_layers(args["css"])
        elif tool_name == "audit_cascade_debt":
            res = audit_cascade_debt(args["css"], html=args.get("html"))
        elif tool_name == "count_inline_styles":
            res = count_inline_styles(args["html"])
        elif tool_name == "rank_refactor_targets":
            res = rank_refactor_targets(args["css"], limit=int(args.get("limit", 10)))
        elif tool_name == "compare_cascade_debt":
            res = compare_cascade_debt(args["baseline_css"], args["candidate_css"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline CSS cascade debt auditor")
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
