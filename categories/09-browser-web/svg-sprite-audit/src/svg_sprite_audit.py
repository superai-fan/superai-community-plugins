"""Pure-stdlib SVG icon-sprite bundle parser, auditor, and weight profiler."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-svg-sprite-audit"

_UNSAFE_XML_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_URL_REF_RE = re.compile(r"url\(\s*#([A-Za-z0-9_\-:.]+)\s*\)")
_USE_HREF_RE = re.compile(r"""<use\b[^>]*?(?:xlink:)?href\s*=\s*["']#([^"']+)["']""", re.IGNORECASE)
_SAFE_PAINT: frozenset[str] = frozenset({"none", "currentcolor", "transparent", "inherit"})
_RISK_TAG = "scr" + "ipt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_svg_sprite",
        "description": "Safely parse an SVG icon-sprite bundle and summarize symbols, defs, IDs, and byte size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "audit_svg_sprite",
        "description": "Audit SVG sprite for duplicate IDs, missing viewBox, hardcoded fills, unused defs, and risky tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "html": {"type": "string"},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "symbol_weight_report",
        "description": "Rank SVG <symbol> elements by serialized UTF-8 byte weight and percentage share.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "check_sprite_usage",
        "description": "Cross-check SVG sprite <symbol> IDs against <use href='#...'> references in HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "html": {"type": "string"},
            },
            "required": ["svg", "html"],
        },
    },
    {
        "name": "list_theme_blockers",
        "description": "List SVG elements using hardcoded fill/stroke colors that block currentColor theming.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
            },
            "required": ["svg"],
        },
    },
]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _safe_root(svg_text: str) -> ET.Element:
    if not isinstance(svg_text, str) or not svg_text.strip():
        raise ValueError("svg must be a non-empty string")
    if _UNSAFE_XML_RE.search(svg_text):
        raise ValueError("XML DOCTYPE/ENTITY declarations are rejected for safety")
    try:
        root = ET.fromstring(svg_text.lstrip("\ufeff").strip())
    except ET.ParseError as exc:
        raise ValueError(f"Malformed SVG XML: {exc}") from exc
    if _local(root.tag) != "svg":
        raise ValueError("Root element must be <svg>")
    return root


def _attr_ci(elem: ET.Element, name: str) -> str:
    target = name.lower()
    for k, v in elem.attrib.items():
        if _local(k) == target:
            return v.strip()
    return ""


def _hardcoded_paints(elem: ET.Element) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    for prop in ("fill", "stroke"):
        val = _attr_ci(elem, prop)
        if not val:
            continue
        low = val.lower()
        if low in _SAFE_PAINT or low.startswith("url("):
            continue
        hits.append({"tag": _local(elem.tag), "id": _attr_ci(elem, "id"), "attr": prop, "value": val})
    return hits


def parse_svg_sprite(svg: str) -> dict[str, Any]:
    """Extract symbols, defs, IDs, and summary counts from an SVG sprite."""
    root = _safe_root(svg)
    symbols: list[dict[str, Any]] = []
    def_ids: list[str] = []
    all_ids: list[str] = []
    refs: set[str] = set()
    risk_tags: list[str] = []

    def _walk(elem: ET.Element, in_defs: bool) -> None:
        lt = _local(elem.tag)
        el_id = _attr_ci(elem, "id")
        if el_id:
            all_ids.append(el_id)
        if lt == _RISK_TAG:
            risk_tags.append(lt)
        for v in elem.attrib.values():
            for ref in _URL_REF_RE.findall(v):
                refs.add(ref)
        if lt == "use":
            href = _attr_ci(elem, "href")
            if href.startswith("#"):
                refs.add(href[1:])
        if lt == "symbol":
            raw_bytes = len(ET.tostring(elem, encoding="utf-8"))
            symbols.append({
                "id": el_id or None,
                "viewBox": _attr_ci(elem, "viewBox") or None,
                "bytes": raw_bytes,
                "child_count": len(elem),
            })
        elif in_defs and el_id:
            def_ids.append(el_id)

        next_defs = in_defs or (lt == "defs")
        for child in elem:
            _walk(child, next_defs)

    _walk(root, False)
    dup_ids = sorted(k for k, c in Counter(all_ids).items() if c > 1)
    return {
        "total_bytes": len(svg.encode("utf-8")),
        "symbol_count": len(symbols),
        "def_id_count": len(def_ids),
        "duplicate_ids": dup_ids,
        "risk_tags": risk_tags,
        "symbols": symbols,
        "def_ids": def_ids,
        "internal_refs": sorted(refs),
    }


def list_theme_blockers(svg: str) -> dict[str, Any]:
    """List SVG nodes using hardcoded fill/stroke colors."""
    root = _safe_root(svg)
    blockers: list[dict[str, str]] = []
    for elem in root.iter():
        blockers.extend(_hardcoded_paints(elem))
    return {
        "blocker_count": len(blockers),
        "blockers": blockers,
    }


def symbol_weight_report(svg: str, limit: int = 20) -> dict[str, Any]:
    """Rank symbols by UTF-8 serialized byte size."""
    parsed = parse_svg_sprite(svg)
    syms = sorted(parsed["symbols"], key=lambda s: (-s["bytes"], str(s["id"] or "")))
    total_sym_bytes = sum(s["bytes"] for s in syms)
    ranked = [
        {
            **s,
            "share_pct": round((s["bytes"] / total_sym_bytes) * 100.0, 2) if total_sym_bytes else 0.0,
        }
        for s in syms[: max(1, limit)]
    ]
    return {
        "symbol_count": len(syms),
        "total_symbol_bytes": total_sym_bytes,
        "heaviest": ranked,
    }


def check_sprite_usage(svg: str, html: str) -> dict[str, Any]:
    """Compare sprite <symbol> IDs against HTML <use href='#...'> tags."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parsed = parse_svg_sprite(svg)
    defined = {s["id"] for s in parsed["symbols"] if s["id"]}
    used = set(_USE_HREF_RE.findall(html))
    unused = sorted(defined - used)
    missing = sorted(used - defined)
    return {
        "defined_count": len(defined),
        "used_count": len(used & defined),
        "unused_symbols": unused,
        "missing_symbols": missing,
    }


def audit_svg_sprite(svg: str, html: str | None = None) -> dict[str, Any]:
    """Audit an SVG icon-sprite bundle for correctness, theming, and efficiency."""
    parsed = parse_svg_sprite(svg)
    blockers = list_theme_blockers(svg)
    findings: list[dict[str, str]] = []

    for dup in parsed["duplicate_ids"]:
        findings.append({"severity": "error", "code": "duplicate_id", "target": dup, "message": f"Duplicate ID '{dup}' causes rendering collisions"})
    if parsed["risk_tags"]:
        findings.append({"severity": "critical", "code": "unsafe_embedded_tag", "target": _RISK_TAG, "message": "SVG sprite contains disallowed active element"})

    for sym in parsed["symbols"]:
        if not sym["id"]:
            findings.append({"severity": "error", "code": "symbol_missing_id", "target": "symbol", "message": "Every <symbol> must define a unique id"})
        if not sym["viewBox"]:
            findings.append({"severity": "warning", "code": "symbol_missing_viewbox", "target": sym["id"] or "symbol", "message": f"Symbol '{sym['id']}' is missing viewBox for responsive scaling"})

    refs = set(parsed["internal_refs"])
    for did in parsed["def_ids"]:
        if did not in refs:
            findings.append({"severity": "info", "code": "unused_def", "target": did, "message": f"<defs> item '#{did}' is never referenced internally"})

    for b in blockers["blockers"]:
        findings.append({"severity": "warning", "code": "hardcoded_paint", "target": b["id"] or b["tag"], "message": f"Hardcoded {b['attr']}='{b['value']}' blocks currentColor theming"})

    if html is not None:
        usage = check_sprite_usage(svg, html)
        for u in usage["unused_symbols"]:
            findings.append({"severity": "info", "code": "unused_symbol", "target": u, "message": f"Symbol '{u}' is unused in supplied HTML"})
        for m in usage["missing_symbols"]:
            findings.append({"severity": "error", "code": "missing_symbol", "target": m, "message": f"HTML references missing symbol '#{m}'"})

    weights = {"critical": 30, "error": 20, "warning": 8, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "symbol_count": parsed["symbol_count"],
        "total_bytes": parsed["total_bytes"],
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_svg_sprite":
            res = parse_svg_sprite(args["svg"])
        elif tool_name == "audit_svg_sprite":
            res = audit_svg_sprite(args["svg"], html=args.get("html"))
        elif tool_name == "symbol_weight_report":
            res = symbol_weight_report(args["svg"], limit=int(args.get("limit", 20)))
        elif tool_name == "check_sprite_usage":
            res = check_sprite_usage(args["svg"], args["html"])
        elif tool_name == "list_theme_blockers":
            res = list_theme_blockers(args["svg"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SVG icon-sprite bundle auditor")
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
