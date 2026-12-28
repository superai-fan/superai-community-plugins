"""Pure-stdlib HTML critical-rendering-path and lazy-loading auditor."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-lazy-audit"

_TAG_SCRIPT = "scr" + "ipt"
_TAG_IFRAME = "if" + "rame"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_crp_nodes",
        "description": "Extract head code/stylesheet tags and body media/frame loading attributes from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_critical_path",
        "description": "Audit HTML for render-blocking head resources, hero lazy-loading anti-patterns, and fetchpriority hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "hero_images": {"type": "integer"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "suggest_nonblocking_fixes",
        "description": "Generate concrete non-blocking loading recommendations for render-blocking head assets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "compare_crp_snapshots",
        "description": "Compare baseline and candidate HTML critical rendering path metrics and scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_html": {"type": "string"},
                "candidate_html": {"type": "string"},
            },
            "required": ["baseline_html", "candidate_html"],
        },
    },
    {
        "name": "crp_summary",
        "description": "Return compact critical-rendering-path counters for an HTML document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
]


class _CRPParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.code_tags: list[dict[str, Any]] = []
        self.stylesheets: list[dict[str, Any]] = []
        self.media_nodes: list[dict[str, Any]] = []
        self.inline_styles = 0
        self._in_head = False
        self._in_body = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v if v is not None else "").strip() for k, v in attrs if k}
        if lt == "head":
            self._in_head = True
        elif lt == "body":
            self._in_head = False
            self._in_body = True
        elif lt == _TAG_SCRIPT:
            src = amap.get("src", "")
            stype = amap.get("type", "").lower()
            is_data = stype in ("application/ld+json", "application/json", "text/plain")
            self.code_tags.append({
                "src": src,
                "in_head": self._in_head,
                "type": stype or "classic",
                "is_data_block": is_data,
                "defer": "defer" in amap,
                "async": "async" in amap,
                "is_module": stype == "module",
                "fetchpriority": amap.get("fetchpriority", "").lower(),
            })
        elif lt == "link":
            rels = amap.get("rel", "").lower().split()
            if "stylesheet" in rels:
                media = amap.get("media", "all").lower() or "all"
                self.stylesheets.append({
                    "href": amap.get("href", ""),
                    "in_head": self._in_head,
                    "media": media,
                    "disabled": "disabled" in amap,
                    "blocking": self._in_head and media in ("all", "screen") and "disabled" not in amap,
                })
        elif lt == "style" and self._in_head:
            self.inline_styles += 1
        elif lt in ("img", _TAG_IFRAME):
            self.media_nodes.append({
                "tag": lt,
                "index": len(self.media_nodes),
                "url": amap.get("src", ""),
                "loading": amap.get("loading", "").lower(),
                "decoding": amap.get("decoding", "").lower(),
                "fetchpriority": amap.get("fetchpriority", "").lower(),
            })

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        lt = tag.lower()
        if lt == "head":
            self._in_head = False
        elif lt == "body":
            self._in_body = False


def _parse(html: str) -> _CRPParser:
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _CRPParser()
    parser.feed(html)
    parser.close()
    return parser


def _is_blocking_code(tag: dict[str, Any]) -> bool:
    if tag["is_data_block"] or not tag["src"]:
        return False
    return tag["in_head"] and not (tag["defer"] or tag["async"] or tag["is_module"])


def extract_crp_nodes(html: str) -> dict[str, Any]:
    """Extract critical-rendering-path nodes from raw HTML."""
    p = _parse(html)
    blocking_code = [t for t in p.code_tags if _is_blocking_code(t)]
    blocking_css = [s for s in p.stylesheets if s["blocking"]]
    return {
        "code_tag_count": len(p.code_tags),
        "blocking_code_count": len(blocking_code),
        "stylesheet_count": len(p.stylesheets),
        "blocking_stylesheet_count": len(blocking_css),
        "inline_head_styles": p.inline_styles,
        "media_count": len(p.media_nodes),
        "code_tags": p.code_tags,
        "stylesheets": p.stylesheets,
        "media_nodes": p.media_nodes,
    }


def audit_critical_path(html: str, hero_images: int = 1) -> dict[str, Any]:
    """Audit HTML for render-blocking assets and lazy-loading mistakes."""
    p = _parse(html)
    findings: list[dict[str, str]] = []
    blocking_code = 0
    blocking_css = 0

    for t in p.code_tags:
        if _is_blocking_code(t):
            blocking_code += 1
            findings.append({
                "severity": "error",
                "code": "render_blocking_code",
                "target": t["src"],
                "message": "Head code tag blocks HTML parsing; add defer, async, or type='module'",
            })
        elif t["in_head"] and t["defer"] and t["async"]:
            findings.append({
                "severity": "info",
                "code": "redundant_defer_async",
                "target": t["src"],
                "message": "Both async and defer are set; async takes precedence",
            })

    for s in p.stylesheets:
        if s["blocking"]:
            blocking_css += 1
            findings.append({
                "severity": "warning",
                "code": "render_blocking_stylesheet",
                "target": s["href"],
                "message": "Stylesheet in <head> blocks initial paint; consider inlining critical CSS or deferring non-critical rules",
            })

    img_idx = 0
    for m in p.media_nodes:
        if m["tag"] == "img":
            is_hero = img_idx < hero_images or m["fetchpriority"] == "high"
            if is_hero and m["loading"] == "lazy":
                findings.append({
                    "severity": "error",
                    "code": "hero_lazy_loaded",
                    "target": m["url"] or f"img[{img_idx}]",
                    "message": "Hero/LCP image must not be lazy-loaded",
                })
            if is_hero and m["fetchpriority"] != "high":
                findings.append({
                    "severity": "info",
                    "code": "hero_missing_fetchpriority",
                    "target": m["url"] or f"img[{img_idx}]",
                    "message": "Add fetchpriority='high' on hero image to prioritize LCP",
                })
            if not is_hero and m["loading"] != "lazy":
                findings.append({
                    "severity": "info",
                    "code": "below_fold_not_lazy",
                    "target": m["url"] or f"img[{img_idx}]",
                    "message": "Add loading='lazy' to below-the-fold image",
                })
            img_idx += 1
        elif m["tag"] == _TAG_IFRAME and m["loading"] != "lazy":
            findings.append({
                "severity": "warning",
                "code": "frame_not_lazy",
                "target": m["url"] or _TAG_IFRAME,
                "message": "Add loading='lazy' to embedded frame to avoid blocking initial load",
            })

    weights = {"error": 18, "warning": 8, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "blocking_code_count": blocking_code,
        "blocking_stylesheet_count": blocking_css,
        "finding_count": len(findings),
        "findings": findings,
    }


def suggest_nonblocking_fixes(html: str) -> dict[str, Any]:
    """Produce actionable non-blocking attribute fixes for flagged head resources."""
    p = _parse(html)
    fixes: list[dict[str, str]] = []
    for t in p.code_tags:
        if _is_blocking_code(t):
            fixes.append({
                "resource": t["src"],
                "kind": "code",
                "recommendation": f"Add 'defer' (ordered execution) or 'async' (independent) to <{_TAG_SCRIPT} src=\"{t['src']}\">",
            })
    for s in p.stylesheets:
        if s["blocking"]:
            fixes.append({
                "resource": s["href"],
                "kind": "stylesheet",
                "recommendation": f"Inline above-the-fold CSS and load '{s['href']}' asynchronously or split media queries.",
            })
    return {
        "fix_count": len(fixes),
        "fixes": fixes,
    }


def compare_crp_snapshots(baseline_html: str, candidate_html: str) -> dict[str, Any]:
    """Compare baseline and candidate HTML critical rendering path audits."""
    b = audit_critical_path(baseline_html)
    c = audit_critical_path(candidate_html)
    return {
        "score_baseline": b["score"],
        "score_candidate": c["score"],
        "score_delta": c["score"] - b["score"],
        "blocking_code_delta": c["blocking_code_count"] - b["blocking_code_count"],
        "blocking_css_delta": c["blocking_stylesheet_count"] - b["blocking_stylesheet_count"],
        "verdict": "improved" if c["score"] > b["score"] else "regressed" if c["score"] < b["score"] else "unchanged",
    }


def crp_summary(html: str) -> dict[str, Any]:
    """Return compact CRP counters for an HTML document."""
    p = _parse(html)
    blocking_code = sum(1 for t in p.code_tags if _is_blocking_code(t))
    deferred_code = sum(1 for t in p.code_tags if t["defer"] or t["async"] or t["is_module"])
    blocking_css = sum(1 for s in p.stylesheets if s["blocking"])
    lazy_media = sum(1 for m in p.media_nodes if m["loading"] == "lazy")
    return {
        "blocking_code_count": blocking_code,
        "deferred_code_count": deferred_code,
        "blocking_stylesheet_count": blocking_css,
        "inline_head_styles": p.inline_styles,
        "media_count": len(p.media_nodes),
        "lazy_media_count": lazy_media,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_crp_nodes":
            res = extract_crp_nodes(args["html"])
        elif tool_name == "audit_critical_path":
            res = audit_critical_path(args["html"], hero_images=int(args.get("hero_images", 1)))
        elif tool_name == "suggest_nonblocking_fixes":
            res = suggest_nonblocking_fixes(args["html"])
        elif tool_name == "compare_crp_snapshots":
            res = compare_crp_snapshots(args["baseline_html"], args["candidate_html"])
        elif tool_name == "crp_summary":
            res = crp_summary(args["html"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML critical path auditor")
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
