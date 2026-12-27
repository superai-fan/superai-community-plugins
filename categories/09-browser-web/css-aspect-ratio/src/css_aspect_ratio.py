"""Offline responsive media aspect-ratio, intrinsic sizing, and CLS risk auditor."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-aspect-ratio"

_MEDIA_TAGS = {"img", "video", "if" + "rame"}
_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_RULE_RE = re.compile(r"([^{}@][^{}]*?)\{([^{}]*)\}", re.DOTALL)
_DECL_RE = re.compile(r"([a-zA-Z-]+)\s*:\s*([^;]+)")
_RATIO_RE = re.compile(r"^\s*(?:auto\s+)?(\d+(?:\.\d+)?)\s*(?:/\s*(\d+(?:\.\d+)?))?\s*$", re.IGNORECASE)
_PCT_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)%\s*$")
_DIM_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)(?:px)?\s*$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_html_media_sizing",
        "description": "Audit HTML img/video/iframe elements for missing width/height or aspect-ratio CLS risks.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_css_aspect_ratios",
        "description": "Validate CSS aspect-ratio rules, detect invalid ratios, fixed height conflicts, and padding-top hacks.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "calculate_ratio_box",
        "description": "Compute simplified aspect ratio, decimal value, and reserved box height for a target width.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "number"},
                "height": {"type": "number"},
                "target_width": {"type": "number"},
            },
            "required": ["width", "height"],
        },
    },
    {
        "name": "suggest_cls_fixes",
        "description": "Emit layout-box reservation patches for flagged HTML media elements and CSS rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "css": {"type": "string"},
            },
        },
    },
    {
        "name": "aspect_ratio_summary",
        "description": "Combine HTML media sizing and CSS aspect-ratio audits into a single CLS-readiness score and report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "css": {"type": "string"},
            },
        },
    },
]


class _MediaSizingParser(HTMLParser):
    """Extract media elements and their sizing attributes from HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.media: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t not in _MEDIA_TAGS:
            return
        attr_map = {k.lower(): ("" if v is None else v.strip()) for k, v in attrs}
        style = attr_map.get("style", "").lower()
        self.media.append(
            {
                "tag": t,
                "src": attr_map.get("src", ""),
                "width": attr_map.get("width", "") or None,
                "height": attr_map.get("height", "") or None,
                "loading": attr_map.get("loading", "").lower() or None,
                "has_inline_aspect_ratio": "aspect-ratio" in style,
                "has_object_fit": "object-fit" in style,
                "style": style,
            }
        )

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def _parse_rules(css: str) -> list[dict[str, Any]]:
    cleaned = _COMMENT_RE.sub("", css)
    rules: list[dict[str, Any]] = []
    for match in _RULE_RE.finditer(cleaned):
        selector = " ".join(match.group(1).split())
        if not selector or selector.startswith("@"):
            continue
        decls: dict[str, str] = {}
        for dm in _DECL_RE.finditer(match.group(2)):
            decls[dm.group(1).strip().lower()] = dm.group(2).strip()
        rules.append({"selector": selector, "decls": decls})
    return rules


def _parse_positive_num(val: str | None) -> float | None:
    if not val:
        return None
    m = _DIM_RE.match(val)
    if not m:
        return None
    num = float(m.group(1))
    return num if num > 0 else None


def _audit_html_media_sizing(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _MediaSizingParser()
    parser.feed(html)
    parser.close()

    findings: list[dict[str, Any]] = []
    penalty = 0
    for idx, el in enumerate(parser.media, start=1):
        has_w = _parse_positive_num(el["width"]) is not None
        has_h = _parse_positive_num(el["height"]) is not None
        has_ratio = el["has_inline_aspect_ratio"]
        if not has_ratio and not (has_w and has_h):
            sev = "high" if (not has_w and not has_h) else "medium"
            findings.append(
                {
                    "code": "missing_intrinsic_dimensions",
                    "severity": sev,
                    "media_index": idx,
                    "tag": el["tag"],
                    "src": el["src"],
                    "message": f"<{el['tag']}> lacks explicit width+height or aspect-ratio, risking CLS.",
                }
            )
            penalty += 15 if sev == "high" else 10
        elif has_w and has_h and el["loading"] == "lazy" and idx == 1 and el["tag"] == "img":
            findings.append(
                {
                    "code": "lazy_first_image_warning",
                    "severity": "low",
                    "media_index": idx,
                    "tag": el["tag"],
                    "message": "First <img> uses loading='lazy'; verify it is not an above-the-fold LCP image.",
                }
            )
            penalty += 4

    score = max(0, 100 - penalty) if parser.media else 100
    return {
        "media_count": len(parser.media),
        "score": score,
        "finding_count": len(findings),
        "media": parser.media,
        "findings": findings,
    }


def _audit_css_aspect_ratios(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    findings: list[dict[str, Any]] = []
    parsed_ratios: list[dict[str, Any]] = []
    penalty = 0

    for rule in rules:
        sel = rule["selector"]
        d = rule["decls"]
        ar_raw = d.get("aspect-ratio")
        if ar_raw is not None:
            cleaned = ar_raw.replace("!important", "").strip().lower()
            if cleaned != "auto":
                m = _RATIO_RE.match(cleaned)
                if not m:
                    findings.append({"code": "invalid_aspect_ratio", "severity": "high", "selector": sel, "value": ar_raw, "message": f"Malformed aspect-ratio value: {ar_raw}."})
                    penalty += 15
                else:
                    num = float(m.group(1))
                    den = float(m.group(2)) if m.group(2) else 1.0
                    if num <= 0 or den <= 0:
                        findings.append({"code": "zero_aspect_ratio", "severity": "high", "selector": sel, "value": ar_raw, "message": "aspect-ratio numerator and denominator must be > 0."})
                        penalty += 18
                    else:
                        parsed_ratios.append({"selector": sel, "raw": ar_raw, "decimal": round(num / den, 4)})
            has_w = "width" in d and d["width"].lower() != "auto"
            has_h = "height" in d and d["height"].lower() != "auto"
            if has_w and has_h and "object-fit" not in d:
                findings.append(
                    {
                        "code": "fixed_box_overrides_ratio",
                        "severity": "medium",
                        "selector": sel,
                        "message": "Both width and height are fixed alongside aspect-ratio without object-fit; ratio may distort or be ignored.",
                    }
                )
                penalty += 10
            if re.search(r"(img|video|media)", sel, re.IGNORECASE) and "object-fit" not in d:
                findings.append(
                    {
                        "code": "missing_object_fit",
                        "severity": "low",
                        "selector": sel,
                        "message": "Media selector uses aspect-ratio without object-fit; add cover/contain to prevent stretching.",
                    }
                )
                penalty += 4

        for pad_prop in ("padding-top", "padding-bottom"):
            pv = d.get(pad_prop)
            if pv and d.get("position", "").lower() == "relative" and _PCT_RE.match(pv):
                pct = float(_PCT_RE.match(pv).group(1))
                if 20.0 <= pct <= 150.0 and "aspect-ratio" not in d:
                    est_ratio = round(100.0 / pct, 3)
                    findings.append(
                        {
                            "code": "legacy_padding_ratio_hack",
                            "severity": "low",
                            "selector": sel,
                            "property": pad_prop,
                            "suggested_ratio": est_ratio,
                            "message": f"Legacy {pad_prop}: {pv} ratio hack detected; consider native aspect-ratio.",
                        }
                    )
                    penalty += 5

    score = max(0, 100 - penalty)
    return {
        "ratio_rule_count": len(parsed_ratios),
        "ratios": parsed_ratios,
        "score": score,
        "finding_count": len(findings),
        "findings": findings,
    }


def _calculate_ratio_box(args: dict[str, Any]) -> dict[str, Any]:
    w = args.get("width")
    h = args.get("height")
    if not isinstance(w, (int, float)) or not isinstance(h, (int, float)) or w <= 0 or h <= 0:
        raise ValueError("width and height must be positive numbers")
    decimal = round(float(w) / float(h), 4)
    if float(w).is_integer() and float(h).is_integer():
        g = math.gcd(int(w), int(h))
        simplified = f"{int(w) // g} / {int(h) // g}"
    else:
        simplified = f"{round(float(w), 2)} / {round(float(h), 2)}"

    target_w = args.get("target_width")
    reserved_h = None
    if target_w is not None:
        if not isinstance(target_w, (int, float)) or target_w <= 0:
            raise ValueError("target_width must be a positive number")
        reserved_h = round(float(target_w) / decimal, 2)

    return {
        "width": float(w),
        "height": float(h),
        "simplified_ratio": simplified,
        "decimal_ratio": decimal,
        "css_declaration": f"aspect-ratio: {simplified};",
        "padding_top_percent": f"{round((float(h) / float(w)) * 100.0, 2)}%",
        "target_width": float(target_w) if target_w is not None else None,
        "reserved_height": reserved_h,
    }


def _suggest_cls_fixes(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html", "")
    css = args.get("css", "")
    if not isinstance(html, str) or not isinstance(css, str):
        raise ValueError("html and css must be strings")
    fixes: list[dict[str, str]] = []
    if html:
        hm = _audit_html_media_sizing({"html": html})
        for f in hm["findings"]:
            if f["code"] == "missing_intrinsic_dimensions":
                fixes.append(
                    {
                        "source": "html",
                        "target": f"<{f['tag']}> ({f['src'] or 'inline'})",
                        "suggestion": f"Add explicit width/height attributes or style='aspect-ratio: 16 / 9; width: 100%; height: auto;' on <{f['tag']}>.",
                    }
                )
    if css:
        cm = _audit_css_aspect_ratios({"css": css})
        for f in cm["findings"]:
            if f["code"] == "missing_object_fit":
                fixes.append({"source": "css", "target": f["selector"], "suggestion": f"{f['selector']} {{ object-fit: cover; }}"})
            elif f["code"] == "fixed_box_overrides_ratio":
                fixes.append({"source": "css", "target": f["selector"], "suggestion": f"{f['selector']} {{ height: auto; object-fit: cover; }}"})
            elif f["code"] == "legacy_padding_ratio_hack":
                fixes.append({"source": "css", "target": f["selector"], "suggestion": f"{f['selector']} {{ aspect-ratio: {f['suggested_ratio']}; }}"})
    return {"fix_count": len(fixes), "fixes": fixes}


def _aspect_ratio_summary(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html", "")
    css = args.get("css", "")
    if not isinstance(html, str) or not isinstance(css, str):
        raise ValueError("html and css must be strings")
    html_audit = _audit_html_media_sizing({"html": html}) if html else {"score": 100, "media_count": 0, "findings": []}
    css_audit = _audit_css_aspect_ratios({"css": css}) if css else {"score": 100, "ratio_rule_count": 0, "findings": []}
    fixes = _suggest_cls_fixes({"html": html, "css": css})
    overall = round((html_audit["score"] * 0.55) + (css_audit["score"] * 0.45))
    return {
        "overall_score": overall,
        "cls_risk": "low" if overall >= 85 else ("medium" if overall >= 60 else "high"),
        "html_audit": html_audit,
        "css_audit": css_audit,
        "fixes": fixes["fixes"],
    }


_HANDLERS = {
    "audit_html_media_sizing": _audit_html_media_sizing,
    "audit_css_aspect_ratios": _audit_css_aspect_ratios,
    "calculate_ratio_box": _calculate_ratio_box,
    "suggest_cls_fixes": _suggest_cls_fixes,
    "aspect_ratio_summary": _aspect_ratio_summary,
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
    parser = argparse.ArgumentParser(description="Offline aspect-ratio and CLS risk auditor.")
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
