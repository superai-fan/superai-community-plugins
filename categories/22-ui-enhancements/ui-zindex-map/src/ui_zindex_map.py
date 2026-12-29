"""CSS Stacking-Context & Z-Index Scale Map plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ui-zindex-map"

DEFAULT_SCALE = [
    ("base", 0),
    ("raised", 10),
    ("sticky", 100),
    ("header", 200),
    ("dropdown", 300),
    ("overlay", 400),
    ("modal", 500),
    ("popover", 600),
    ("toast", 700),
    ("tooltip", 800),
]

LAYER_KEYWORDS = [
    ("tooltip", ("tooltip", "hint")),
    ("toast", ("toast", "snackbar", "notif")),
    ("popover", ("popover", "context-menu")),
    ("modal", ("modal", "dialog", "drawer")),
    ("overlay", ("overlay", "backdrop", "scrim", "mask")),
    ("dropdown", ("dropdown", "menu", "select", "listbox")),
    ("header", ("header", "navbar", "topbar", "appbar")),
    ("sticky", ("sticky", "pinned", "affix")),
    ("raised", ("card", "badge", "fab")),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_stacking_map",
        "description": (
            "Extract z-index declarations and CSS stacking-context triggers (transform, "
            "opacity < 1, isolation, filter, fixed/sticky, will-change, contain)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "CSS stylesheet text to analyze."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_zindex_risks",
        "description": (
            "Flag z-index magic numbers, duplicate layer collisions, unpositioned z-index "
            "rules, negative z-index traps, and inverted overlay/modal ordering."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "CSS stylesheet text to audit."},
                "magic_threshold": {
                    "type": "integer",
                    "description": "Absolute z-index value considered a magic number (default 999).",
                },
            },
            "required": ["css"],
        },
    },
    {
        "name": "propose_zindex_scale",
        "description": (
            "Map extracted selectors to semantic --z-* design tokens and emit a clean "
            ":root custom property scale."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "CSS stylesheet text to normalize."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "render_zindex_svg",
        "description": (
            "Render a self-contained zero-CDN inline SVG layer ladder showing selectors "
            "sorted by z-index with collision and magic-number highlights."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "CSS stylesheet text to visualize."},
                "title": {"type": "string", "description": "Optional SVG title."},
            },
            "required": ["css"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*[\s\S]*?\*/", lambda m: "\n" * m.group(0).count("\n"), css)


def _extract_blocks(css: str) -> list[dict[str, Any]]:
    cleaned = _strip_comments(css)
    blocks: list[dict[str, Any]] = []
    buf: list[str] = []
    selector = ""
    start_line = 1
    line = 1
    for ch in cleaned:
        if ch == "\n":
            line += 1
        if ch == "{":
            header = " ".join("".join(buf).split())
            buf = []
            if header.startswith("@"):
                continue
            selector = header
            start_line = line
        elif ch == "}":
            body = "".join(buf).strip()
            buf = []
            if selector:
                blocks.append({"selector": selector, "body": body, "line": start_line})
                selector = ""
        else:
            buf.append(ch)
    return blocks


def _parse_decls(body: str) -> dict[str, str]:
    decls: dict[str, str] = {}
    for chunk in body.split(";"):
        if ":" not in chunk:
            continue
        k, v = chunk.split(":", 1)
        key = k.strip().lower()
        val = v.strip()
        if key and val:
            decls[key] = val
    return decls


def _detect_stacking_triggers(decls: dict[str, str]) -> list[str]:
    triggers: list[str] = []
    pos = decls.get("position", "").lower()
    if pos in {"fixed", "sticky"}:
        triggers.append(f"position:{pos}")
    z_raw = decls.get("z-index", "").strip().lower()
    if pos in {"relative", "absolute"} and z_raw and z_raw != "auto":
        triggers.append(f"position:{pos}+z-index")
    if decls.get("isolation", "").lower() == "isolate":
        triggers.append("isolation:isolate")
    if "transform" in decls and decls["transform"].lower() != "none":
        triggers.append("transform")
    if "filter" in decls and decls["filter"].lower() != "none":
        triggers.append("filter")
    if "backdrop-filter" in decls and decls["backdrop-filter"].lower() != "none":
        triggers.append("backdrop-filter")
    if "perspective" in decls and decls["perspective"].lower() != "none":
        triggers.append("perspective")
    if "clip-path" in decls and decls["clip-path"].lower() != "none":
        triggers.append("clip-path")
    if "mix-blend-mode" in decls and decls["mix-blend-mode"].lower() != "normal":
        triggers.append("mix-blend-mode")
    if "opacity" in decls:
        try:
            op = float(decls["opacity"].strip())
            if op < 1.0:
                triggers.append(f"opacity:{op}")
        except ValueError:
            triggers.append("opacity:expr")
    contain = decls.get("contain", "").lower()
    if any(tok in contain for tok in ("layout", "paint", "strict", "content")):
        triggers.append(f"contain:{contain}")
    will_change = decls.get("will-change", "").lower()
    if any(tok in will_change for tok in ("transform", "opacity", "filter", "backdrop-filter")):
        triggers.append(f"will-change:{will_change}")
    return triggers


def _parse_z_int(raw: str) -> tuple[int | None, bool]:
    """Return (int_value, is_token_var) for a z-index value."""
    text = raw.strip()
    if text.startswith("var("):
        return None, True
    clean = text.replace("!important", "").strip()
    if re.fullmatch(r"[+-]?\d+", clean):
        return int(clean), False
    return None, False


def extract_stacking_map(css: str) -> dict[str, Any]:
    """Extract all CSS rules with z-index or stacking-context triggers."""
    if not isinstance(css, str):
        raise ValueError("css must be a string.")

    entries: list[dict[str, Any]] = []
    for blk in _extract_blocks(css):
        decls = _parse_decls(blk["body"])
        triggers = _detect_stacking_triggers(decls)
        z_raw = decls.get("z-index")
        if z_raw is None and not triggers:
            continue
        z_val, is_var = _parse_z_int(z_raw) if z_raw is not None else (None, False)
        pos = decls.get("position", "static").lower()
        entries.append({
            "selector": blk["selector"],
            "line": blk["line"],
            "position": pos,
            "z_index_raw": z_raw,
            "z_index": z_val,
            "uses_var_token": is_var,
            "creates_stacking_context": bool(triggers),
            "triggers": triggers,
            "important": bool(z_raw and "!important" in z_raw.lower()),
        })

    numeric = [e["z_index"] for e in entries if e["z_index"] is not None]
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "total_entries": len(entries),
            "with_z_index": sum(1 for e in entries if e["z_index_raw"] is not None),
            "stacking_contexts": sum(1 for e in entries if e["creates_stacking_context"]),
            "min_z_index": min(numeric) if numeric else None,
            "max_z_index": max(numeric) if numeric else None,
        },
        "entries": entries,
    }


def _guess_layer(selector: str) -> str:
    low = selector.lower()
    for layer, keywords in LAYER_KEYWORDS:
        if any(kw in low for kw in keywords):
            return layer
    return "base"


def audit_zindex_risks(css: str, magic_threshold: int = 999) -> dict[str, Any]:
    """Audit CSS for magic numbers, duplicate z-index values, and layering hazards."""
    if not isinstance(css, str):
        raise ValueError("css must be a string.")
    if magic_threshold < 10:
        raise ValueError("magic_threshold must be >= 10.")

    extracted = extract_stacking_map(css)
    entries = extracted["entries"]
    issues: list[dict[str, Any]] = []
    by_z: dict[int, list[dict[str, Any]]] = {}

    for entry in entries:
        z_val = entry["z_index"]
        if entry["important"]:
            issues.append({
                "rule": "z-index-important",
                "severity": "warning",
                "selector": entry["selector"],
                "line": entry["line"],
                "message": "z-index uses !important, escalating specificity wars.",
                "fix": "Replace with a semantic --z-* variable on the proper stacking layer.",
            })
        if entry["z_index_raw"] is not None and not entry["uses_var_token"]:
            if entry["position"] == "static" and not entry["creates_stacking_context"]:
                issues.append({
                    "rule": "z-index-without-positioning",
                    "severity": "error",
                    "selector": entry["selector"],
                    "line": entry["line"],
                    "message": "z-index has no effect on statically positioned elements outside flex/grid.",
                    "fix": "Add position: relative (or verify parent is flex/grid).",
                })
        if z_val is None:
            continue
        if z_val != 0:
            by_z.setdefault(z_val, []).append(entry)
        if abs(z_val) >= magic_threshold:
            issues.append({
                "rule": "z-index-magic-number",
                "severity": "warning",
                "selector": entry["selector"],
                "line": entry["line"],
                "message": f"z-index: {z_val} exceeds magic-number threshold ({magic_threshold}).",
                "fix": "Normalize onto a tiered scale (e.g. 0..800 via CSS custom properties).",
            })
        if z_val < 0:
            issues.append({
                "rule": "z-index-negative-trap",
                "severity": "warning",
                "selector": entry["selector"],
                "line": entry["line"],
                "message": f"Negative z-index ({z_val}) may disappear behind opaque parent backgrounds.",
                "fix": "Add isolation: isolate on the parent container so negative layers stay scoped.",
            })

    for z_val, group in sorted(by_z.items()):
        if len(group) > 1:
            names = ", ".join(g["selector"] for g in group)
            issues.append({
                "rule": "z-index-collision",
                "severity": "warning",
                "selector": names,
                "line": group[0]["line"],
                "message": f"{len(group)} selectors share z-index: {z_val}, causing source-order fragility.",
                "fix": "Assign distinct semantic tokens or wrap independent widgets with isolation: isolate.",
            })

    scale_order = {name: idx for idx, (name, _) in enumerate(DEFAULT_SCALE)}
    layered = [
        (entry, _guess_layer(entry["selector"]))
        for entry in entries
        if entry["z_index"] is not None
    ]
    for i, (e1, l1) in enumerate(layered):
        for e2, l2 in layered[i + 1 :]:
            if l1 == "base" or l2 == "base" or l1 == l2:
                continue
            if scale_order[l1] > scale_order[l2] and e1["z_index"] < e2["z_index"]:
                high_e, high_l, low_e, low_l = e1, l1, e2, l2
            elif scale_order[l2] > scale_order[l1] and e2["z_index"] < e1["z_index"]:
                high_e, high_l, low_e, low_l = e2, l2, e1, l1
            else:
                continue
            issues.append({
                "rule": "layer-order-inversion",
                "severity": "error",
                "selector": f"{high_e['selector']} vs {low_e['selector']}",
                "line": high_e["line"],
                "message": f"Higher layer '{high_l}' ({high_e['z_index']}) sits below '{low_l}' ({low_e['z_index']}).",
                "fix": f"Assign --z-{high_l} above --z-{low_l}.",
            })

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "entries_audited": len(entries),
            "errors": errors,
            "warnings": warnings,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def propose_zindex_scale(css: str) -> dict[str, Any]:
    """Map CSS selectors onto a clean semantic --z-* custom property scale."""
    extracted = extract_stacking_map(css)
    scale_map = dict(DEFAULT_SCALE)
    mappings: list[dict[str, Any]] = []

    for entry in extracted["entries"]:
        if entry["z_index_raw"] is None:
            continue
        layer = _guess_layer(entry["selector"])
        mappings.append({
            "selector": entry["selector"],
            "current_z_index": entry["z_index_raw"],
            "recommended_token": f"--z-{layer}",
            "recommended_value": scale_map[layer],
        })

    root_lines = [":root {"]
    for name, val in DEFAULT_SCALE:
        root_lines.append(f"  --z-{name}: {val};")
    root_lines.append("}")
    return {
        "plugin_id": PLUGIN_ID,
        "root_css": "\n".join(root_lines),
        "scale": [{"token": f"--z-{n}", "value": v} for n, v in DEFAULT_SCALE],
        "mappings": mappings,
    }


def render_zindex_svg(css: str, title: str = "CSS Z-Index & Stacking Layer Map") -> dict[str, Any]:
    """Render a zero-CDN inline SVG ladder chart of z-index layers."""
    extracted = extract_stacking_map(css)
    z_entries = sorted(
        [e for e in extracted["entries"] if e["z_index"] is not None],
        key=lambda e: e["z_index"],
        reverse=True,
    )
    freq: dict[int, int] = {}
    for e in z_entries:
        freq[e["z_index"]] = freq.get(e["z_index"], 0) + 1

    width = 680
    row_h = 34
    top_y = 60
    rows = max(1, len(z_entries))
    height = top_y + rows * row_h + 28
    max_abs = max([abs(e["z_index"]) for e in z_entries] + [100])

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{html.escape(title)}">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff" rx="8" />',
        f'<text x="20" y="34" font-family="system-ui, sans-serif" font-size="16" font-weight="700" fill="#111827">{html.escape(title)}</text>',
        f'<text x="20" y="50" font-family="system-ui, sans-serif" font-size="11" fill="#4b5563">{len(z_entries)} numeric z-index layers | {extracted["summary"]["stacking_contexts"]} stacking contexts</text>',
    ]
    for idx, entry in enumerate(z_entries):
        y = top_y + idx * row_h + 6
        z_val = entry["z_index"]
        is_magic = abs(z_val) >= 999
        is_dup = z_val != 0 and freq.get(z_val, 0) > 1
        color = "#dc2626" if is_magic else ("#d97706" if is_dup else "#2563eb")
        bar_w = max(8.0, (abs(z_val) / max_abs) * 340.0)
        sel = html.escape(entry["selector"][:28])
        parts.append(f'<text x="20" y="{y + 15}" font-family="monospace" font-size="11" fill="#1f2937">{sel}</text>')
        parts.append(f'<rect x="240" y="{y + 2}" width="{round(bar_w, 1)}" height="18" rx="4" fill="{color}" />')
        tag = " magic" if is_magic else (" collision" if is_dup else "")
        parts.append(f'<text x="{round(248 + bar_w, 1)}" y="{y + 15}" font-family="system-ui, sans-serif" font-size="11" fill="#374151">{z_val}{tag}</text>')

    parts.append("</svg>")
    return {
        "plugin_id": PLUGIN_ID,
        "svg": "\n".join(parts),
        "layer_count": len(z_entries),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_stacking_map":
        return extract_stacking_map(args.get("css", ""))
    if name == "audit_zindex_risks":
        return audit_zindex_risks(
            css=args.get("css", ""),
            magic_threshold=int(args.get("magic_threshold", 999)),
        )
    if name == "propose_zindex_scale":
        return propose_zindex_scale(args.get("css", ""))
    if name == "render_zindex_svg":
        return render_zindex_svg(
            css=args.get("css", ""),
            title=str(args.get("title", "CSS Z-Index & Stacking Layer Map")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="CSS Stacking-Context & Z-Index Scale Map CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
