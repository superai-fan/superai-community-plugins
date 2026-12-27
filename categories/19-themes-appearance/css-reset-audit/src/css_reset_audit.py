"""Modern CSS Reset & Cascade Layer Auditor.

Clean-room pure Python 3.12 stdlib auditor inspecting CSS stylesheets for
@layer ordering, box-sizing and prefers-reduced-motion resets, unlayered
overrides, and element-default leaks, plus a modern reset generator.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-reset-audit"

CANONICAL_LAYER_ORDER: tuple[str, ...] = (
    "reset",
    "tokens",
    "base",
    "layout",
    "components",
    "utilities",
    "overrides",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_css_reset",
        "description": "Audit a CSS stylesheet for modern reset essentials (box-sizing, media defaults, form font inherit, reduced motion).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_cascade_layers",
        "description": "Analyze @layer declarations, ordering, and unlayered rule blocks that accidentally beat layered CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "generate_modern_reset",
        "description": "Emit a clean modern CSS reset wrapped optionally inside '@layer reset'.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "use_layer": {"type": "boolean", "description": "Wrap reset inside @layer reset (default true)."},
                "layer_name": {"type": "string", "description": "Reset layer identifier (default 'reset')."},
                "include_balance_headings": {"type": "boolean"},
            },
        },
    },
    {
        "name": "lint_layer_order",
        "description": "Verify a declared @layer order list against canonical specificity escalation order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            },
            "required": ["layers"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def lint_layer_order(layers: list[str]) -> dict[str, Any]:
    """Check whether a declared @layer order respects canonical cascade progression."""
    if not isinstance(layers, list) or not layers:
        raise ValueError("layers must be a non-empty list of layer names.")
    clean = [str(item).strip().lower() for item in layers if str(item).strip()]
    issues: list[str] = []
    seen: set[str] = set()
    duplicates: list[str] = []
    for name in clean:
        if name in seen and name not in duplicates:
            duplicates.append(name)
        seen.add(name)
    if duplicates:
        issues.append(f"Duplicate layer declarations: {duplicates}.")

    known_positions = [
        (name, CANONICAL_LAYER_ORDER.index(name))
        for name in clean
        if name in CANONICAL_LAYER_ORDER
    ]
    for i in range(len(known_positions) - 1):
        name_a, pos_a = known_positions[i]
        name_b, pos_b = known_positions[i + 1]
        if pos_a > pos_b:
            issues.append(f"Layer '{name_a}' appears before '{name_b}', inverting canonical cascade order.")

    return {
        "valid": len(issues) == 0,
        "layers": clean,
        "duplicates": duplicates,
        "canonical_reference": list(CANONICAL_LAYER_ORDER),
        "issues": issues,
    }


def _find_top_level_blocks(css: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    idx = 0
    n = len(css)
    while idx < n:
        pos = css.find("{", idx)
        if pos == -1:
            break
        # Skip semicolon-terminated @layer statements before the block header.
        header_raw = css[idx:pos]
        if ";" in header_raw:
            header_raw = header_raw.rsplit(";", 1)[-1]
        header = " ".join(header_raw.split())
        depth = 1
        cur = pos + 1
        while cur < n and depth > 0:
            if css[cur] == "{":
                depth += 1
            elif css[cur] == "}":
                depth -= 1
            cur += 1
        body = css[pos + 1 : cur - 1]
        if header:
            blocks.append((header, body))
        idx = cur
    return blocks


def audit_cascade_layers(css: str) -> dict[str, Any]:
    """Audit @layer declarations, blocks, and unlayered override leaks."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    cleaned = _strip_comments(css)
    order_decls = re.findall(r"@layer\s+([a-zA-Z0-9_.,\s-]+);", cleaned)
    declared_order: list[str] = []
    for stmt in order_decls:
        for tok in stmt.split(","):
            t = tok.strip()
            if t:
                declared_order.append(t)

    blocks = _find_top_level_blocks(cleaned)
    layered_blocks: list[str] = []
    unlayered_selectors: list[str] = []
    for header, _ in blocks:
        if header.lower().startswith("@layer "):
            layered_blocks.append(header[7:].strip())
        elif header.lower().startswith("@media"):
            continue
        elif header.lower().startswith("@keyframes"):
            continue
        else:
            unlayered_selectors.append(header)

    findings: list[dict[str, str]] = []
    order_lint = lint_layer_order(declared_order) if declared_order else None
    if not declared_order:
        findings.append({"code": "missing_layer_order", "severity": "info", "message": "Add a leading '@layer reset, tokens, base, components, utilities;' declaration."})
    elif order_lint and not order_lint["valid"]:
        for msg in order_lint["issues"]:
            findings.append({"code": "layer_order_issue", "severity": "warning", "message": msg})
    if layered_blocks and unlayered_selectors:
        findings.append({
            "code": "unlayered_override",
            "severity": "warning",
            "message": f"Found {len(unlayered_selectors)} unlayered rule(s) that always override @layer styles.",
        })

    return {
        "declared_order": declared_order,
        "layered_block_count": len(layered_blocks),
        "unlayered_block_count": len(unlayered_selectors),
        "unlayered_selectors": unlayered_selectors[:15],
        "order_valid": order_lint["valid"] if order_lint else None,
        "findings": findings,
    }


def audit_css_reset(css: str) -> dict[str, Any]:
    """Audit a CSS stylesheet for modern reset coverage and hygiene pitfalls."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    cleaned = _strip_comments(css)
    low = cleaned.lower()
    checks: dict[str, bool] = {
        "box_sizing_border_box": "border-box" in low and "box-sizing" in low,
        "body_margin_zero": bool(re.search(r"body\s*\{[^}]*margin\s*[:]\s*0", low)),
        "media_max_width": bool(re.search(r"(?:img|svg|video|canvas)[^{]*\{[^}]*max-width\s*[:]\s*100%", low)),
        "form_font_inherit": bool(re.search(r"(?:input|button|select|textarea)[^{]*\{[^}]*font\s*[:]\s*inherit", low)),
        "reduced_motion_reset": "prefers-reduced-motion" in low,
        "cascade_layer_used": "@layer" in low,
    }
    findings: list[dict[str, str]] = []
    if not checks["box_sizing_border_box"]:
        findings.append({"code": "missing_box_sizing", "severity": "warning", "message": "Set box-sizing: border-box on *, *::before, *::after."})
    if not checks["body_margin_zero"]:
        findings.append({"code": "missing_body_margin_reset", "severity": "info", "message": "Reset default body margin to 0."})
    if not checks["media_max_width"]:
        findings.append({"code": "missing_media_responsive", "severity": "warning", "message": "Set display: block; max-width: 100% on img, svg, video, and canvas."})
    if not checks["form_font_inherit"]:
        findings.append({"code": "missing_form_font_inherit", "severity": "info", "message": "Add font: inherit on input, button, textarea, and select elements."})
    if not checks["reduced_motion_reset"]:
        findings.append({"code": "missing_reduced_motion", "severity": "warning", "message": "Include @media (prefers-reduced-motion: reduce) baseline safeguards."})
    if re.search(r"\*\s*\{\s*margin\s*[:]\s*0\s*;\s*padding\s*[:]\s*0", low):
        findings.append({"code": "universal_margin_padding_zero", "severity": "warning", "message": "Avoid aggressive '* { margin: 0; padding: 0; }'; scope resets deliberately."})
    if re.search(r"outline\s*[:]\s*(?:none|0)\b", low) and "focus-visible" not in low:
        findings.append({"code": "outline_removed_no_focus_visible", "severity": "error", "message": "Removing outline without :focus-visible breaks keyboard accessibility."})

    penalties = {"error": 25, "warning": 12, "info": 5}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in findings))
    return {
        "score": score,
        "checks": checks,
        "finding_count": len(findings),
        "findings": findings,
    }


def generate_modern_reset(
    use_layer: bool = True,
    layer_name: str = "reset",
    include_balance_headings: bool = True,
) -> dict[str, Any]:
    """Emit a compact modern CSS reset stylesheet."""
    safe_layer = re.sub(r"[^a-zA-Z0-9_-]+", "-", layer_name.strip()).strip("-") or "reset"
    core_lines = [
        "*, *::before, *::after {",
        "  box-sizing: border-box;",
        "}",
        "body {",
        "  margin: 0;",
        "  line-height: 1.5;",
        "  -webkit-font-smoothing: antialiased;",
        "}",
        "img, picture, video, canvas, svg {",
        "  display: block;",
        "  max-width: 100%;",
        "}",
        "input, button, textarea, select {",
        "  font: inherit;",
        "}",
        "p, h1, h2, h3, h4, h5, h6 {",
        "  overflow-wrap: break-word;",
        "}",
    ]
    if include_balance_headings:
        core_lines.extend([
            "h1, h2, h3, h4 {",
            "  text-wrap: balance;",
            "}",
        ])
    core_lines.extend([
        "@media (prefers-reduced-motion: reduce) {",
        "  *, *::before, *::after {",
        "    animation-duration: 1ms !important;",
        "    animation-iteration-count: 1 !important;",
        "    transition-duration: 1ms !important;",
        "    scroll-behavior: auto !important;",
        "  }",
        "}",
    ])
    if use_layer:
        indented = "\n".join(f"  {ln}" for ln in core_lines)
        css = f"@layer {safe_layer}, tokens, base, components, utilities;\n\n@layer {safe_layer} {{\n{indented}\n}}"
    else:
        css = "\n".join(core_lines)
    return {
        "use_layer": use_layer,
        "layer_name": safe_layer if use_layer else None,
        "audit_score": audit_css_reset(css)["score"],
        "css": css,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "audit_css_reset":
            data = audit_css_reset(css=args["css"])
        elif name == "audit_cascade_layers":
            data = audit_cascade_layers(css=args["css"])
        elif name == "generate_modern_reset":
            data = generate_modern_reset(
                use_layer=bool(args.get("use_layer", True)),
                layer_name=args.get("layer_name", "reset"),
                include_balance_headings=bool(args.get("include_balance_headings", True)),
            )
        elif name == "lint_layer_order":
            data = lint_layer_order(layers=args["layers"])
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Modern CSS Reset & Cascade Layer Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
