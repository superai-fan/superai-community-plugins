"""Pure-stdlib CSS spacing-scale linter, off-grid pixel detector, and token rewriter."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ui-spacing-audit"

_SPACING_PROPS = (
    r"margin(?:-(?:top|right|bottom|left|inline|inline-start|inline-end|block|block-start|block-end))?"
    r"|padding(?:-(?:top|right|bottom|left|inline|inline-start|inline-end|block|block-start|block-end))?"
    r"|gap|row-gap|column-gap"
)

_DECL_PATTERN = rf"((?:{_SPACING_PROPS}))[ \t]*:[ \t]*([^;{{}}]+)"

_DEFAULT_TOKEN_PX = (0, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80, 96)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_css_spacing",
        "description": "Scan CSS margin, padding, and gap declarations against a 4px or 8px spacing scale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "base_px": {"type": "integer", "enum": [4, 8], "default": 4},
                "root_px": {"type": "number", "default": 16},
            },
            "required": ["css"],
        },
    },
    {
        "name": "suggest_spacing_tokens",
        "description": "Generate a :root spacing scale and map off-grid values to nearest tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "base_px": {"type": "integer", "enum": [4, 8], "default": 4},
                "root_px": {"type": "number", "default": 16},
            },
            "required": ["css"],
        },
    },
    {
        "name": "rewrite_css_spacing",
        "description": "Rewrite off-grid CSS spacing declarations to snapped px or var(--space-*) tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "base_px": {"type": "integer", "enum": [4, 8], "default": 4},
                "root_px": {"type": "number", "default": 16},
                "use_vars": {"type": "boolean", "default": False},
            },
            "required": ["css"],
        },
    },
    {
        "name": "compute_spacing_histogram",
        "description": "Compute spacing value frequency histogram and detect near-duplicate sprawl.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "root_px": {"type": "number", "default": 16},
            },
            "required": ["css"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", lambda m: " " * len(m.group(0)), css, flags=re.DOTALL)


def _token_to_px(token: str, root_px: float) -> float | None:
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)(px|rem)", token.strip().lower())
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2)
    return val * root_px if unit == "rem" else val


def _nearest_grid(px: float, base_px: int) -> float:
    sign = -1.0 if px < 0 else 1.0
    snapped = round(abs(px) / base_px) * base_px
    return float(sign * snapped)


def _is_on_grid(px: float, base_px: int) -> bool:
    if abs(px) < 1e-6 or abs(abs(px) - 1.0) < 1e-6:
        return True
    rem = abs(px) % base_px
    return rem < 1e-6 or abs(rem - base_px) < 1e-6


def _token_name_for_px(px: float) -> str:
    mag = int(round(abs(px)))
    return f"--space-{mag}"


def scan_css_spacing(css: str, base_px: int = 4, root_px: float = 16.0) -> dict[str, Any]:
    """Audit CSS margin, padding, and gap values against a spacing scale."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    if base_px not in (4, 8):
        raise ValueError("base_px must be 4 or 8")
    cleaned = _strip_comments(css)
    off_grid: list[dict[str, Any]] = []
    on_grid_count = 0
    var_count = len(re.findall(r"var\(\s*--space", cleaned))

    for lineno, line in enumerate(cleaned.splitlines(), start=1):
        for match in re.finditer(_DECL_PATTERN, line, flags=re.IGNORECASE):
            prop = match.group(1).lower()
            raw_val = match.group(2).replace("!important", "").strip()
            for tok in raw_val.split():
                px = _token_to_px(tok, root_px)
                if px is None:
                    continue
                if _is_on_grid(px, base_px):
                    on_grid_count += 1
                else:
                    snapped = _nearest_grid(px, base_px)
                    off_grid.append(
                        {
                            "line": lineno,
                            "property": prop,
                            "raw": tok,
                            "px": round(px, 2),
                            "snapped_px": round(snapped, 2),
                            "suggested_token": _token_name_for_px(snapped),
                        }
                    )

    total = on_grid_count + len(off_grid)
    compliance = round((on_grid_count / total) * 100.0, 1) if total > 0 else 100.0
    return {
        "base_px": base_px,
        "checked_values": total,
        "on_grid_count": on_grid_count,
        "off_grid_count": len(off_grid),
        "var_usage_count": var_count,
        "compliance_pct": compliance,
        "all_aligned": len(off_grid) == 0,
        "off_grid_items": off_grid,
    }


def suggest_spacing_tokens(css: str, base_px: int = 4, root_px: float = 16.0) -> dict[str, Any]:
    """Generate a :root spacing scale and map off-grid values to nearest tokens."""
    scan = scan_css_spacing(css, base_px=base_px, root_px=root_px)
    scale_px = [p for p in _DEFAULT_TOKEN_PX if p % base_px == 0]
    css_lines = [":root {"]
    for p in scale_px:
        rem = p / root_px
        rem_text = f"{rem:.4f}".rstrip("0").rstrip(".") or "0"
        css_lines.append(f"  --space-{p}: {rem_text}rem; /* {p}px */")
    css_lines.append("}")

    mappings = sorted(
        {
            (item["raw"], item["snapped_px"], item["suggested_token"])
            for item in scan["off_grid_items"]
        }
    )
    return {
        "base_px": base_px,
        "off_grid_count": scan["off_grid_count"],
        "token_css": "\n".join(css_lines),
        "mappings": [
            {"raw": r, "snapped_px": s, "suggested_token": t}
            for r, s, t in mappings
        ],
    }


def rewrite_css_spacing(
    css: str,
    base_px: int = 4,
    root_px: float = 16.0,
    use_vars: bool = False,
) -> dict[str, Any]:
    """Deterministically rewrite off-grid spacing literals to snapped px or var(--space-*)."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    if base_px not in (4, 8):
        raise ValueError("base_px must be 4 or 8")
    replacements = 0

    def rewrite_decl(match: re.Match[str]) -> str:
        nonlocal replacements
        prop = match.group(1)
        val_part = match.group(2)

        def repl_tok(tm: re.Match[str]) -> str:
            nonlocal replacements
            raw = tm.group(0)
            px = _token_to_px(raw, root_px)
            if px is None:
                return raw
            if not _is_on_grid(px, base_px):
                snapped = _nearest_grid(px, base_px)
                replacements += 1
                if use_vars and snapped >= 0:
                    return f"var({_token_name_for_px(snapped)})"
                return f"{int(round(snapped))}px"
            if use_vars and px in _DEFAULT_TOKEN_PX and px >= 0:
                replacements += 1
                return f"var({_token_name_for_px(px)})"
            return raw

        new_val = re.sub(r"-?\d+(?:\.\d+)?(?:px|rem)\b", repl_tok, val_part)
        return f"{prop}: {new_val.strip()}"

    rewritten = re.sub(_DECL_PATTERN, rewrite_decl, css, flags=re.IGNORECASE)
    return {
        "base_px": base_px,
        "use_vars": use_vars,
        "replacement_count": replacements,
        "rewritten_css": rewritten,
    }


def compute_spacing_histogram(css: str, root_px: float = 16.0) -> dict[str, Any]:
    """Count spacing value frequencies and flag near-duplicate pixel sprawl."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    cleaned = _strip_comments(css)
    counts: Counter[float] = Counter()

    for match in re.finditer(_DECL_PATTERN, cleaned, flags=re.IGNORECASE):
        raw_val = match.group(2).replace("!important", "").strip()
        for tok in raw_val.split():
            px = _token_to_px(tok, root_px)
            if px is not None:
                counts[round(px, 1)] += 1

    sorted_vals = sorted(counts.keys())
    near_dups: list[list[float]] = []
    for i in range(len(sorted_vals) - 1):
        a, b = sorted_vals[i], sorted_vals[i + 1]
        if 0 < (b - a) <= 2.0 and a > 1.0:
            near_dups.append([a, b])

    return {
        "total_occurrences": sum(counts.values()),
        "unique_count": len(counts),
        "histogram": {f"{k:g}px": v for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))},
        "near_duplicates": near_dups,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-ui-spacing-audit."""
    args = arguments or {}
    if name == "scan_css_spacing":
        if "css" not in args:
            raise ValueError("Missing required argument: css")
        return scan_css_spacing(str(args["css"]), base_px=int(args.get("base_px", 4)), root_px=float(args.get("root_px", 16)))
    if name == "suggest_spacing_tokens":
        if "css" not in args:
            raise ValueError("Missing required argument: css")
        return suggest_spacing_tokens(str(args["css"]), base_px=int(args.get("base_px", 4)), root_px=float(args.get("root_px", 16)))
    if name == "rewrite_css_spacing":
        if "css" not in args:
            raise ValueError("Missing required argument: css")
        return rewrite_css_spacing(
            str(args["css"]),
            base_px=int(args.get("base_px", 4)),
            root_px=float(args.get("root_px", 16)),
            use_vars=bool(args.get("use_vars", False)),
        )
    if name == "compute_spacing_histogram":
        if "css" not in args:
            raise ValueError("Missing required argument: css")
        return compute_spacing_histogram(str(args["css"]), root_px=float(args.get("root_px", 16)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS Spacing-Scale & Off-Grid Pixel Linter")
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
