"""Offline CSS @layer ordering, cascade-layer override, and unlayered-style leak auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-layers-audit"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_ORDER_STMT_RE = re.compile(r"@layer\s+([^{;]+);", re.IGNORECASE)
_LAYER_OPEN_RE = re.compile(r"@layer(?:\s+([a-zA-Z0-9_.-]+))?\s*\{", re.IGNORECASE)
_SELECTOR_BLOCK_RE = re.compile(r"([^{}@][^{}]*?)\{([^{}]*)\}", re.DOTALL)
_IMPORTANT_RE = re.compile(r"!important\b", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_css_layers",
        "description": "Extract upfront @layer order statements, @layer blocks, and unlayered CSS rules.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_layer_leaks",
        "description": "Flag unlayered-style leaks, undeclared layer names, anonymous layers, and duplicate order items.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_layer_important",
        "description": "Detect !important declarations inside @layer blocks that invert cascade-layer precedence.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "compare_layer_precedence",
        "description": "Compare cascade precedence between two layer names (or 'unlayered') for normal and !important rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "first_layer": {"type": "string"},
                "second_layer": {"type": "string"},
            },
            "required": ["css", "first_layer", "second_layer"],
        },
    },
    {
        "name": "layers_audit_summary",
        "description": "Produce a combined @layer audit score, leak findings, !important inversions, and refactor plan.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
]


def _extract_layer_blocks(css: str) -> tuple[list[dict[str, Any]], list[tuple[int, int]]]:
    blocks: list[dict[str, Any]] = []
    spans: list[tuple[int, int]] = []
    for match in _LAYER_OPEN_RE.finditer(css):
        name = match.group(1).strip() if match.group(1) else None
        start = match.start()
        body_start = match.end()
        depth = 1
        idx = body_start
        while idx < len(css) and depth > 0:
            if css[idx] == "{":
                depth += 1
            elif css[idx] == "}":
                depth -= 1
            idx += 1
        body = css[body_start : max(body_start, idx - 1)]
        blocks.append(
            {
                "name": name,
                "anonymous": name is None,
                "line": css.count("\n", 0, start) + 1,
                "important_count": len(_IMPORTANT_RE.findall(body)),
                "rule_count": len(list(_SELECTOR_BLOCK_RE.finditer(body))),
                "body": body,
            }
        )
        spans.append((start, idx))
    return blocks, spans


def _mask_spans(css: str, spans: list[tuple[int, int]]) -> str:
    chars = list(css)
    for start, end in spans:
        for i in range(start, min(len(chars), end)):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def _analyze(css: str) -> dict[str, Any]:
    cleaned = _COMMENT_RE.sub("", css)
    order_list: list[str] = []
    duplicate_order: list[str] = []
    for om in _ORDER_STMT_RE.finditer(cleaned):
        for part in om.group(1).split(","):
            name = part.strip()
            if not name:
                continue
            if name in order_list:
                duplicate_order.append(name)
            else:
                order_list.append(name)

    blocks, spans = _extract_layer_blocks(cleaned)
    masked = _mask_spans(cleaned, spans)
    masked = _ORDER_STMT_RE.sub("", masked)
    unlayered_rules = [
        {"selector": " ".join(m.group(1).split()), "line": masked.count("\n", 0, m.start()) + 1}
        for m in _SELECTOR_BLOCK_RE.finditer(masked)
        if m.group(1).strip() and not m.group(1).strip().startswith("@")
    ]

    effective_order = list(order_list)
    for b in blocks:
        if b["name"] and b["name"] not in effective_order:
            effective_order.append(b["name"])

    return {
        "declared_order": order_list,
        "effective_order": effective_order,
        "duplicate_order": duplicate_order,
        "blocks": blocks,
        "unlayered_rules": unlayered_rules,
    }


def _extract_css_layers(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    info = _analyze(css)
    return {
        "declared_order": info["declared_order"],
        "effective_order": info["effective_order"],
        "block_count": len(info["blocks"]),
        "unlayered_rule_count": len(info["unlayered_rules"]),
        "blocks": [{k: v for k, v in b.items() if k != "body"} for b in info["blocks"]],
        "unlayered_rules": info["unlayered_rules"],
    }


def _audit_layer_leaks(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    info = _analyze(css)
    findings: list[dict[str, Any]] = []
    penalty = 0

    if info["blocks"] and not info["declared_order"]:
        findings.append({"code": "missing_upfront_layer_order", "severity": "medium", "message": "Add an upfront '@layer ...;' statement so cascade order does not depend on import order."})
        penalty += 12

    if info["duplicate_order"]:
        findings.append({"code": "duplicate_layer_order", "severity": "low", "layers": info["duplicate_order"], "message": f"Duplicate layer name(s) in order statement: {', '.join(info['duplicate_order'])}."})
        penalty += 5

    declared_set = set(info["declared_order"])
    for b in info["blocks"]:
        if b["anonymous"]:
            findings.append({"code": "anonymous_layer_block", "severity": "medium", "line": b["line"], "message": "Anonymous @layer block cannot be targeted or reordered elsewhere."})
            penalty += 10
        elif declared_set and b["name"] not in declared_set:
            findings.append({"code": "undeclared_layer_name", "severity": "medium", "layer": b["name"], "line": b["line"], "message": f"Layer '{b['name']}' is not listed in the upfront @layer order statement."})
            penalty += 10

    if info["blocks"] and info["unlayered_rules"]:
        findings.append(
            {
                "code": "unlayered_style_leak",
                "severity": "high",
                "count": len(info["unlayered_rules"]),
                "selectors": [r["selector"] for r in info["unlayered_rules"][:10]],
                "message": f"{len(info['unlayered_rules'])} unlayered rule(s) will override all @layer styles regardless of specificity.",
            }
        )
        penalty += min(35, 12 + len(info["unlayered_rules"]) * 4)

    return {
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _audit_layer_important(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    info = _analyze(css)
    findings: list[dict[str, Any]] = []
    total_imp = 0
    for b in info["blocks"]:
        if b["important_count"] > 0:
            total_imp += b["important_count"]
            findings.append(
                {
                    "code": "important_in_layer",
                    "severity": "medium",
                    "layer": b["name"] or "<anonymous>",
                    "count": b["important_count"],
                    "line": b["line"],
                    "message": f"!important inside @layer '{b['name'] or '<anonymous>'}' inverts cascade layer order (earlier layers win).",
                }
            )
    return {
        "important_in_layer_count": total_imp,
        "score": max(0, 100 - min(50, total_imp * 12)),
        "findings": findings,
    }


def _compare_layer_precedence(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    first = str(args.get("first_layer", "")).strip()
    second = str(args.get("second_layer", "")).strip()
    if not isinstance(css, str) or not first or not second:
        raise ValueError("css, first_layer, and second_layer are required strings")
    info = _analyze(css)
    order = info["effective_order"]

    def rank(name: str) -> int:
        if name.lower() == "unlayered":
            return len(order) + 10
        if name not in order:
            raise ValueError(f"Layer '{name}' not found in stylesheet (known: {', '.join(order) or 'none'})")
        return order.index(name)

    r1, r2 = rank(first), rank(second)
    if r1 == r2:
        normal_winner = "tie"
        imp_winner = "tie"
    else:
        normal_winner = first if r1 > r2 else second
        imp_winner = second if r1 > r2 else first
    return {
        "effective_order": order,
        "first_layer": first,
        "second_layer": second,
        "normal_winner": normal_winner,
        "important_winner": imp_winner,
    }


def _layers_audit_summary(args: dict[str, Any]) -> dict[str, Any]:
    extracted = _extract_css_layers(args)
    leaks = _audit_layer_leaks(args)
    imp = _audit_layer_important(args)
    overall = round((leaks["score"] * 0.7) + (imp["score"] * 0.3))
    plan: list[str] = []
    if extracted["effective_order"]:
        plan.append(f"@layer {', '.join(extracted['effective_order'])};")
    if extracted["unlayered_rule_count"] > 0 and extracted["block_count"] > 0:
        plan.append("Move unlayered rules into an explicit layer (e.g., components or overrides).")
    if imp["important_in_layer_count"] > 0:
        plan.append("Replace !important inside @layer blocks with a higher-priority layer.")
    return {
        "overall_score": overall,
        "effective_order": extracted["effective_order"],
        "leaks": leaks,
        "important": imp,
        "refactor_plan": plan,
    }


_HANDLERS = {
    "extract_css_layers": _extract_css_layers,
    "audit_layer_leaks": _audit_layer_leaks,
    "audit_layer_important": _audit_layer_important,
    "compare_layer_precedence": _compare_layer_precedence,
    "layers_audit_summary": _layers_audit_summary,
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
    parser = argparse.ArgumentParser(description="Offline CSS @layer cascade auditor.")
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
