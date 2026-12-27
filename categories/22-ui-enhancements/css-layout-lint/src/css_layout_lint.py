"""Pure-stdlib CSS specificity calculator, z-index layer auditor, and layout linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-layout-lint"

_LAYER_NAMES = ("base", "raised", "sticky", "dropdown", "overlay", "modal", "popover", "toast", "tooltip")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_selector_specificity",
        "description": "Calculate CSS specificity tuples (id, class, element) and flag deep chains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "selectors": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["selectors"],
        },
    },
    {
        "name": "audit_z_index_layers",
        "description": "Extract z-index layers, flag outliers, and emit a normalized semantic z-index scale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "outlier_threshold": {"type": "integer", "default": 1000},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_css_layout",
        "description": "Lint CSS for !important abuse, z-index outliers, specificity spikes, duplicates, and overflow risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "max_depth": {"type": "integer", "default": 4},
                "max_important": {"type": "integer", "default": 2},
            },
            "required": ["css"],
        },
    },
    {
        "name": "extract_css_rules_summary",
        "description": "Summarize CSS rules, selectors, media queries, and custom property counts.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _parse_rules(css: str) -> tuple[list[dict[str, Any]], int]:
    cleaned = _strip_comments(css)
    media_count = len(re.findall(r"@media\b", cleaned))
    # Unwrap @media / @supports headers naively while preserving inner rules
    rules: list[dict[str, Any]] = []
    idx = 0
    length = len(cleaned)

    def scan_block(start: int) -> int:
        pos = start
        while pos < length:
            open_brace = cleaned.find("{", pos)
            close_brace = cleaned.find("}", pos)
            if close_brace != -1 and (open_brace == -1 or close_brace < open_brace):
                return close_brace + 1
            if open_brace == -1:
                return length
            header = cleaned[pos:open_brace].strip()
            if header.startswith("@media") or header.startswith("@supports") or header.startswith("@layer"):
                pos = scan_block(open_brace + 1)
                continue
            end_brace = cleaned.find("}", open_brace + 1)
            if end_brace == -1:
                return length
            body = cleaned[open_brace + 1 : end_brace]
            if not header.startswith("@keyframes") and not header.startswith("@font-face"):
                decls: list[tuple[str, str]] = []
                for part in body.split(";"):
                    if ":" in part:
                        prop, val = part.split(":", 1)
                        p = prop.strip().lower()
                        v = val.strip()
                        if p:
                            decls.append((p, v))
                selectors = [s.strip() for s in header.split(",") if s.strip()]
                if selectors:
                    rules.append({"selectors": selectors, "declarations": decls})
            pos = end_brace + 1
        return pos

    scan_block(idx)
    return rules, media_count


def _single_specificity(selector: str) -> tuple[tuple[int, int, int], int]:
    sel = selector.strip()
    if not sel:
        return (0, 0, 0), 0
    # Strip :not(...) wrapper but keep inner contents for scoring
    sel = re.sub(r":where\([^)]*\)", "", sel)
    sel = re.sub(r":(not|is|has)\(([^)]*)\)", r" \2 ", sel)

    # Pseudo-elements (::before, ::after, etc.)
    pseudo_elems = re.findall(r"::[A-Za-z-]+", sel)
    sel = re.sub(r"::[A-Za-z-]+", " ", sel)

    # Attribute selectors
    attrs = re.findall(r"\[[^\]]+\]", sel)
    sel = re.sub(r"\[[^\]]+\]", " ", sel)

    # ID selectors
    ids = re.findall(r"#[A-Za-z_-][A-Za-z0-9_-]*", sel)
    sel = re.sub(r"#[A-Za-z_-][A-Za-z0-9_-]*", " ", sel)

    # Class selectors
    classes = re.findall(r"\.[A-Za-z_-][A-Za-z0-9_-]*", sel)
    sel = re.sub(r"\.[A-Za-z_-][A-Za-z0-9_-]*", " ", sel)

    # Pseudo-classes
    pseudo_cls = re.findall(r":[A-Za-z-]+(?:\([^)]*\))?", sel)
    sel = re.sub(r":[A-Za-z-]+(?:\([^)]*\))?", " ", sel)

    # Combinators depth
    depth_tokens = [tok for tok in re.split(r"[\s>+~]+", selector.strip()) if tok]
    depth = len(depth_tokens)

    # Element names
    elems = [tok for tok in re.findall(r"\b[A-Za-z][A-Za-z0-9-]*\b", sel) if tok != "*"]
    a = len(ids)
    b = len(classes) + len(attrs) + len(pseudo_cls)
    c = len(elems) + len(pseudo_elems)
    return (a, b, c), depth


def compute_selector_specificity(selectors: list[str]) -> dict[str, Any]:
    """Compute CSS specificity tuples and sort selectors by weight."""
    if not isinstance(selectors, list) or not selectors:
        raise ValueError("selectors must be a non-empty list")
    items: list[dict[str, Any]] = []
    for raw in selectors:
        spec, depth = _single_specificity(str(raw))
        score = spec[0] * 100 + spec[1] * 10 + spec[2]
        items.append(
            {
                "selector": str(raw).strip(),
                "specificity": list(spec),
                "score": score,
                "depth": depth,
                "deep_chain": depth > 4,
                "has_id": spec[0] > 0,
            }
        )
    items.sort(key=lambda item: (-item["score"], -item["depth"], item["selector"]))
    return {
        "count": len(items),
        "highest": items[0],
        "selectors": items,
    }


def audit_z_index_layers(css: str, outlier_threshold: int = 1000) -> dict[str, Any]:
    """Audit z-index values and propose a clean normalized CSS layer scale."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules, _ = _parse_rules(css)
    entries: list[dict[str, Any]] = []
    outliers: list[dict[str, Any]] = []
    negatives: list[dict[str, Any]] = []
    value_to_selectors: dict[int, list[str]] = {}

    for rule in rules:
        sel_text = ", ".join(rule["selectors"])
        for prop, val in rule["declarations"]:
            if prop != "z-index":
                continue
            cleaned_val = val.replace("!important", "").strip()
            if re.fullmatch(r"-?\d+", cleaned_val):
                num = int(cleaned_val)
                item = {"selector": sel_text, "value": num, "important": "!important" in val}
                entries.append(item)
                value_to_selectors.setdefault(num, []).append(sel_text)
                if num >= outlier_threshold:
                    outliers.append(item)
                if num < 0:
                    negatives.append(item)

    unique_sorted = sorted({e["value"] for e in entries if e["value"] >= 0})
    scale_lines = [":root {"]
    suggested_map: dict[int, str] = {}
    for idx, val in enumerate(unique_sorted):
        layer_name = _LAYER_NAMES[idx] if idx < len(_LAYER_NAMES) else f"layer-{idx}"
        norm_val = (idx + 1) * 10
        suggested_map[val] = f"--z-{layer_name}: {norm_val}"
        scale_lines.append(f"  --z-{layer_name}: {norm_val}; /* was {val} */")
    scale_lines.append("}")

    duplicates = {str(k): v for k, v in value_to_selectors.items() if len(v) > 1}
    return {
        "total_z_index": len(entries),
        "unique_values": unique_sorted,
        "outliers": outliers,
        "negatives": negatives,
        "duplicate_values": duplicates,
        "entries": entries,
        "normalized_scale_css": "\n".join(scale_lines),
    }


def extract_css_rules_summary(css: str) -> dict[str, Any]:
    """Summarize parsed CSS rules, selectors, declarations, media queries, and variables."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules, media_count = _parse_rules(css)
    total_selectors = sum(len(r["selectors"]) for r in rules)
    total_decls = sum(len(r["declarations"]) for r in rules)
    custom_props = sorted({p for r in rules for p, _ in r["declarations"] if p.startswith("--")})
    important_count = sum(1 for r in rules for _, v in r["declarations"] if "!important" in v)
    return {
        "rule_count": len(rules),
        "selector_count": total_selectors,
        "declaration_count": total_decls,
        "media_query_count": media_count,
        "custom_property_count": len(custom_props),
        "important_count": important_count,
        "custom_properties": custom_props,
    }


def audit_css_layout(css: str, max_depth: int = 4, max_important: int = 2) -> dict[str, Any]:
    """Run comprehensive layout quality checks on CSS source text."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules, _ = _parse_rules(css)
    issues: list[dict[str, Any]] = []
    seen_selectors: set[str] = set()
    important_total = 0

    for rule in rules:
        for sel in rule["selectors"]:
            if sel in seen_selectors:
                issues.append({"severity": "warning", "rule": "duplicate-selector", "target": sel, "message": f"Duplicate selector '{sel}'."})
            seen_selectors.add(sel)
            spec, depth = _single_specificity(sel)
            if depth > max_depth:
                issues.append({"severity": "warning", "rule": "deep-selector", "target": sel, "message": f"Selector depth {depth} exceeds {max_depth}."})
            if spec[0] >= 2:
                issues.append({"severity": "warning", "rule": "high-id-specificity", "target": sel, "message": f"Selector uses {spec[0]} IDs, making overrides fragile."})

        sel_label = ", ".join(rule["selectors"])
        for prop, val in rule["declarations"]:
            val_low = val.lower()
            if "!important" in val_low:
                important_total += 1
            if prop in {"width", "min-width"} and "100vw" in val_low:
                issues.append(
                    {
                        "severity": "warning",
                        "rule": "vw-overflow-risk",
                        "target": sel_label,
                        "message": f"'{prop}: {val}' may cause horizontal scrollbars when vertical scrollbars are visible; prefer width: 100%.",
                    }
                )
            if prop in {"width", "min-width"}:
                px_match = re.fullmatch(r"(\d+(?:\.\d+)?)px", val_low.replace("!important", "").strip())
                if px_match and float(px_match.group(1)) >= 1024:
                    issues.append(
                        {
                            "severity": "warning",
                            "rule": "fixed-wide-width",
                            "target": sel_label,
                            "message": f"Fixed '{prop}: {val}' breaks narrower viewports; use max-width or clamp().",
                        }
                    )

    if important_total > max_important:
        issues.append(
            {
                "severity": "error",
                "rule": "important-abuse",
                "target": "stylesheet",
                "message": f"Found {important_total} '!important' declarations (limit {max_important}).",
            }
        )

    z_report = audit_z_index_layers(css)
    for out in z_report["outliers"]:
        issues.append(
            {
                "severity": "warning",
                "rule": "z-index-outlier",
                "target": out["selector"],
                "message": f"Extreme z-index value {out['value']}; adopt a semantic layer scale.",
            }
        )

    penalty = sum(20 if i["severity"] == "error" else 8 for i in issues)
    score = max(0, 100 - penalty)
    return {
        "score": score,
        "healthy": score >= 80 and not any(i["severity"] == "error" for i in issues),
        "important_count": important_total,
        "issue_count": len(issues),
        "issues": issues,
        "summary": extract_css_rules_summary(css),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-css-layout-lint."""
    args = arguments or {}
    if name == "compute_selector_specificity":
        if "selectors" not in args:
            raise ValueError("Missing required argument: selectors")
        return compute_selector_specificity(args["selectors"])
    if name == "audit_z_index_layers":
        if "css" not in args:
            raise ValueError("Missing required argument: css")
        return audit_z_index_layers(str(args["css"]), outlier_threshold=int(args.get("outlier_threshold", 1000)))
    if name == "audit_css_layout":
        if "css" not in args:
            raise ValueError("Missing required argument: css")
        return audit_css_layout(
            str(args["css"]),
            max_depth=int(args.get("max_depth", 4)),
            max_important=int(args.get("max_important", 2)),
        )
    if name == "extract_css_rules_summary":
        if "css" not in args:
            raise ValueError("Missing required argument: css")
        return extract_css_rules_summary(str(args["css"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS Specificity, Z-Index & Overflow Linter")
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
