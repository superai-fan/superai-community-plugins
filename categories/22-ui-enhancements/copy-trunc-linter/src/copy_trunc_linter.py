"""Pure-stdlib UI label rendered-width estimator, truncation auditor, and concise copy rewriter."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-copy-trunc-linter"

_EN_FILLERS = (
    r"^please\s+",
    r"^click\s+here\s+to\s+",
    r"^click\s+to\s+",
    r"^tap\s+to\s+",
    r"\s+right\s+now$",
    r"\s+currently$",
    r"\s+your\s+",
)

_EN_ABBREVS: list[tuple[str, str]] = [
    ("configuration", "config"),
    ("Configuration", "Config"),
    ("settings", "prefs"),
    ("information", "info"),
    ("documentation", "docs"),
    ("environment", "env"),
    ("repository", "repo"),
    ("notification", "alert"),
    ("application", "app"),
    ("preferences", "prefs"),
]

_ZH_FILLERS = (
    "请点击此处",
    "请点击",
    "点击这里",
    "点击此处",
    "请立即",
    "立即进行",
    "您的",
    "你的",
    "当前",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_text_width",
        "description": "Estimate rendered pixel width across EN/CJK scripts for a given font size and weight.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "font_size_px": {"type": "number", "default": 14},
                "bold": {"type": "boolean", "default": False},
                "letter_spacing_px": {"type": "number", "default": 0},
            },
            "required": ["text"],
        },
    },
    {
        "name": "audit_label_truncation",
        "description": "Audit UI labels against container max_width_px and max_lines budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array", "items": {"type": "object"}},
                "default_font_size_px": {"type": "number", "default": 14},
            },
            "required": ["labels"],
        },
    },
    {
        "name": "suggest_concise_rewrite",
        "description": "Condense verbose EN/ZH UI labels to fit inside compact width budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "max_width_px": {"type": "number", "default": 120},
                "font_size_px": {"type": "number", "default": 14},
            },
            "required": ["text"],
        },
    },
    {
        "name": "generate_ellipsis_css",
        "description": "Generate cross-browser single-line ellipsis or multi-line line-clamp CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "class_name": {"type": "string", "default": "ui-trunc"},
                "max_lines": {"type": "integer", "minimum": 1, "default": 1},
            },
        },
    },
]


def _char_em_width(ch: str) -> float:
    code = ord(ch)
    if (0x4E00 <= code <= 0x9FFF) or (0x3000 <= code <= 0x30FF) or (0xAC00 <= code <= 0xD7AF) or (0xFF00 <= code <= 0xFFEF):
        return 1.0
    if ch in "il1.,;:'!|":
        return 0.28
    if ch in "fjrt()[]{}":
        return 0.36
    if ch.isspace():
        return 0.28
    if ch in "mwMW@":
        return 0.84
    if ch.isupper():
        return 0.66
    if ch.isdigit():
        return 0.56
    return 0.52


def estimate_text_width(
    text: str,
    font_size_px: float = 14.0,
    bold: bool = False,
    letter_spacing_px: float = 0.0,
) -> dict[str, Any]:
    """Estimate rendered pixel width across Latin and CJK scripts."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if font_size_px <= 0:
        raise ValueError("font_size_px must be positive")
    em_total = sum(_char_em_width(ch) for ch in text)
    weight_factor = 1.06 if bold else 1.0
    spacing_total = max(0, len(text) - 1) * float(letter_spacing_px)
    px_width = em_total * float(font_size_px) * weight_factor + spacing_total
    cjk_count = sum(1 for ch in text if 0x4E00 <= ord(ch) <= 0x9FFF)
    return {
        "text": text,
        "char_count": len(text),
        "cjk_count": cjk_count,
        "font_size_px": font_size_px,
        "bold": bold,
        "estimated_width_px": round(px_width, 1),
        "em_width": round(em_total, 2),
    }


def suggest_concise_rewrite(
    text: str,
    max_width_px: float = 120.0,
    font_size_px: float = 14.0,
) -> dict[str, Any]:
    """Deterministically condense verbose EN/ZH UI labels."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    orig_w = estimate_text_width(text, font_size_px=font_size_px)["estimated_width_px"]
    rewritten = text.strip()
    steps: list[str] = []

    for pat in _EN_FILLERS:
        updated = re.sub(pat, " ", rewritten, flags=re.IGNORECASE).strip()
        if updated != rewritten:
            rewritten = re.sub(r"\s+", " ", updated)
            steps.append(f"removed_filler:{pat}")
    for filler in _ZH_FILLERS:
        if filler in rewritten:
            rewritten = rewritten.replace(filler, "").strip()
            steps.append(f"removed_zh_filler:{filler}")

    if rewritten and rewritten[0].islower() and text[:1].isupper():
        rewritten = rewritten[0].upper() + rewritten[1:]

    new_w = estimate_text_width(rewritten, font_size_px=font_size_px)["estimated_width_px"]
    if new_w > max_width_px:
        for src, dst in _EN_ABBREVS:
            if src in rewritten:
                rewritten = rewritten.replace(src, dst)
                steps.append(f"abbreviated:{src}->{dst}")
                new_w = estimate_text_width(rewritten, font_size_px=font_size_px)["estimated_width_px"]
                if new_w <= max_width_px:
                    break

    return {
        "original": text,
        "original_width_px": orig_w,
        "suggestion": rewritten,
        "suggested_width_px": new_w,
        "saved_px": round(orig_w - new_w, 1),
        "fits_budget": new_w <= max_width_px,
        "transforms": steps,
    }


def audit_label_truncation(
    labels: list[dict[str, Any]],
    default_font_size_px: float = 14.0,
) -> dict[str, Any]:
    """Audit UI labels against width and line-count budgets."""
    if not isinstance(labels, list) or not labels:
        raise ValueError("labels must be a non-empty list")
    results: list[dict[str, Any]] = []
    truncated_count = 0

    for idx, item in enumerate(labels):
        if not isinstance(item, dict) or "text" not in item or "max_width_px" not in item:
            raise ValueError(f"Label at index {idx} must include 'text' and 'max_width_px'")
        text = str(item["text"])
        lid = str(item.get("id") or f"label-{idx + 1}")
        max_w = float(item["max_width_px"])
        max_lines = max(1, int(item.get("max_lines", 1)))
        fsize = float(item.get("font_size_px", default_font_size_px))
        role = str(item.get("role") or "label")
        bold = bool(item.get("bold", role in {"button", "nav", "tab"}))

        est = estimate_text_width(text, font_size_px=fsize, bold=bold)["estimated_width_px"]
        effective_capacity = max_w * max_lines * (0.94 if max_lines > 1 else 1.0)
        lines_needed = max(1, math.ceil(est / max_w)) if max_w > 0 else 1
        overflows = est > effective_capacity
        overflow_px = round(max(0.0, est - effective_capacity), 1)
        rewrite = suggest_concise_rewrite(text, max_width_px=effective_capacity, font_size_px=fsize) if overflows else None
        if overflows:
            truncated_count += 1

        results.append(
            {
                "id": lid,
                "role": role,
                "text": text,
                "estimated_width_px": est,
                "max_width_px": max_w,
                "max_lines": max_lines,
                "estimated_lines": lines_needed,
                "truncates": overflows,
                "overflow_px": overflow_px,
                "recommended_title_attr": overflows,
                "rewrite": rewrite["suggestion"] if rewrite else None,
            }
        )

    score = max(0, round(((len(results) - truncated_count) / len(results)) * 100.0, 1))
    return {
        "checked_count": len(results),
        "truncated_count": truncated_count,
        "fit_rate_pct": score,
        "all_fit": truncated_count == 0,
        "items": results,
    }


def generate_ellipsis_css(class_name: str = "ui-trunc", max_lines: int = 1) -> dict[str, Any]:
    """Emit cross-browser ellipsis or multi-line line-clamp CSS rules."""
    safe_cls = "".join(ch for ch in class_name if ch.isalnum() or ch in "-_").strip("-_") or "ui-trunc"
    lines = max(1, int(max_lines))
    if lines == 1:
        css = "\n".join(
            [
                f".{safe_cls} {{",
                "  min-width: 0;",
                "  max-width: 100%;",
                "  overflow: hidden;",
                "  text-overflow: ellipsis;",
                "  white-space: nowrap;",
                "}",
            ]
        )
    else:
        css = "\n".join(
            [
                f".{safe_cls} {{",
                "  min-width: 0;",
                "  display: -webkit-box;",
                f"  -webkit-line-clamp: {lines};",
                "  -webkit-box-orient: vertical;",
                "  overflow: hidden;",
                "  overflow-wrap: anywhere;",
                "}",
            ]
        )
    return {
        "class_name": safe_cls,
        "max_lines": lines,
        "css": css,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-copy-trunc-linter."""
    args = arguments or {}
    if name == "estimate_text_width":
        if "text" not in args:
            raise ValueError("Missing required argument: text")
        return estimate_text_width(
            str(args["text"]),
            font_size_px=float(args.get("font_size_px", 14)),
            bold=bool(args.get("bold", False)),
            letter_spacing_px=float(args.get("letter_spacing_px", 0)),
        )
    if name == "audit_label_truncation":
        if "labels" not in args:
            raise ValueError("Missing required argument: labels")
        return audit_label_truncation(args["labels"], default_font_size_px=float(args.get("default_font_size_px", 14)))
    if name == "suggest_concise_rewrite":
        if "text" not in args:
            raise ValueError("Missing required argument: text")
        return suggest_concise_rewrite(
            str(args["text"]),
            max_width_px=float(args.get("max_width_px", 120)),
            font_size_px=float(args.get("font_size_px", 14)),
        )
    if name == "generate_ellipsis_css":
        return generate_ellipsis_css(
            class_name=str(args.get("class_name", "ui-trunc")),
            max_lines=int(args.get("max_lines", 1)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UI Label Truncation, Ellipsis & Wrapping QA")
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
