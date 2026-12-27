"""Pure-stdlib CSS-vs-HTML unused selector scanner, duplicate checker, and pruner."""

from __future__ import annotations

import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-unused-scan"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_CLASS_RE = re.compile(r"\.([A-Za-z_][A-Za-z0-9_\-]*)")
_ID_RE = re.compile(r"#([A-Za-z_][A-Za-z0-9_\-]*)")
_TAG_RE = re.compile(r"(?:^|[\s>+~])([a-zA-Z][a-zA-Z0-9\-]*)")
_PSEUDO_FUNC_RE = re.compile(r":[a-zA-Z\-]+\([^)]*\)")
_PSEUDO_RE = re.compile(r":{1,2}[a-zA-Z\-]+")
_ATTR_RE = re.compile(r"\[[^\]]+\]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_html_tokens",
        "description": "Extract unique element tags, class names, and IDs from HTML document(s).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"description": "Single HTML string or list of HTML strings."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "scan_unused_css",
        "description": "Scan CSS rules against HTML tokens to identify unused selectors and estimated byte savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "html": {"description": "Single HTML string or list of HTML strings."},
                "safelist": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["css", "html"],
        },
    },
    {
        "name": "find_duplicate_declarations",
        "description": "Detect repeated CSS properties within rules and duplicate selector blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "prune_unused_css",
        "description": "Return a pruned CSS stylesheet retaining only used and safelisted rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "html": {"description": "Single HTML string or list of HTML strings."},
                "safelist": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["css", "html"],
        },
    },
    {
        "name": "css_usage_summary",
        "description": "Return compact usage percentages, unused count, and byte-saving metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "html": {"description": "Single HTML string or list of HTML strings."},
                "safelist": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["css", "html"],
        },
    },
]


class _TokenCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: set[str] = set()
        self.classes: set[str] = set()
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.add(tag.lower())
        for k, v in attrs:
            if not k:
                continue
            lk = k.lower()
            val = (v or "").strip()
            if lk == "class" and val:
                for cls in val.split():
                    self.classes.add(cls)
            elif lk == "id" and val:
                self.ids.add(val)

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


def _parse_rules(css: str) -> list[dict[str, Any]]:
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    cleaned = _COMMENT_RE.sub("", css)
    rules: list[dict[str, Any]] = []

    def _walk(text: str, media_wrap: str | None) -> None:
        i = 0
        n = len(text)
        while i < n:
            bo = text.find("{", i)
            if bo == -1:
                break
            sel_block = text[i:bo].strip()
            if ";" in sel_block:
                sel_block = sel_block.rsplit(";", 1)[1].strip()
            body, i = _read_balanced(text, bo)
            slow = sel_block.lower()
            if slow.startswith(("@media", "@supports", "@layer")):
                _walk(body, sel_block)
            elif slow.startswith("@"):
                continue
            else:
                decls: list[tuple[str, str]] = []
                for stmt in body.split(";"):
                    if ":" in stmt:
                        k, v = stmt.split(":", 1)
                        pk = k.strip().lower()
                        if pk:
                            decls.append((pk, v.strip()))
                raw_block = f"{sel_block} {{ {body.strip()} }}"
                rules.append({
                    "media": media_wrap,
                    "selector_group": sel_block,
                    "selectors": [s.strip() for s in sel_block.split(",") if s.strip()],
                    "declarations": decls,
                    "body": body.strip(),
                    "bytes": len(raw_block.encode("utf-8")),
                })

    _walk(cleaned, None)
    return rules


def extract_html_tokens(html: Any) -> dict[str, Any]:
    """Extract unique tags, classes, and IDs from one or more HTML documents."""
    docs = [html] if isinstance(html, str) else list(html) if isinstance(html, list) else None
    if docs is None:
        raise ValueError("html must be a string or list of strings")
    collector = _TokenCollector()
    for doc in docs:
        collector.feed(str(doc))
    collector.close()
    return {
        "tag_count": len(collector.tags),
        "class_count": len(collector.classes),
        "id_count": len(collector.ids),
        "tags": sorted(collector.tags),
        "classes": sorted(collector.classes),
        "ids": sorted(collector.ids),
    }


def _selector_is_used(
    selector: str,
    tags: set[str],
    classes: set[str],
    ids: set[str],
    safelist: list[str],
) -> bool:
    s = selector.strip()
    if s in ("*", ":root", "html", "body"):
        return True
    for pat in safelist:
        if pat == s or (pat.endswith("*") and s.startswith(pat[:-1])) or pat in s:
            return True
    stripped = _ATTR_RE.sub("", _PSEUDO_FUNC_RE.sub("", _PSEUDO_RE.sub("", s)))
    req_classes = _CLASS_RE.findall(stripped)
    req_ids = _ID_RE.findall(stripped)
    without_cls_id = _ID_RE.sub("", _CLASS_RE.sub("", stripped))
    req_tags = [t.lower() for t in _TAG_RE.findall(without_cls_id)]

    if any(c not in classes for c in req_classes):
        return False
    if any(i not in ids for i in req_ids):
        return False
    if any(t not in tags for t in req_tags):
        return False
    return bool(req_classes or req_ids or req_tags)


def scan_unused_css(
    css: str,
    html: Any,
    safelist: list[str] | None = None,
) -> dict[str, Any]:
    """Identify unused CSS selectors and estimate byte savings."""
    tokens = extract_html_tokens(html)
    tags = set(tokens["tags"])
    classes = set(tokens["classes"])
    ids = set(tokens["ids"])
    safe = [str(p).strip() for p in (safelist or []) if str(p).strip()]
    rules = _parse_rules(css)

    total_bytes = len(css.encode("utf-8"))
    used_selectors: list[str] = []
    unused_selectors: list[str] = []
    estimated_saved = 0

    for rule in rules:
        sels = rule["selectors"]
        alive = [s for s in sels if _selector_is_used(s, tags, classes, ids, safe)]
        dead = [s for s in sels if s not in alive]
        used_selectors.extend(alive)
        unused_selectors.extend(dead)
        if not alive and sels:
            estimated_saved += rule["bytes"]
        elif dead and sels:
            estimated_saved += sum(len(d.encode("utf-8")) + 2 for d in dead)

    total_sel = len(used_selectors) + len(unused_selectors)
    used_pct = round((len(used_selectors) / total_sel) * 100.0, 2) if total_sel else 100.0
    return {
        "total_bytes": total_bytes,
        "estimated_bytes_saved": min(total_bytes, estimated_saved),
        "total_selectors": total_sel,
        "used_count": len(used_selectors),
        "unused_count": len(unused_selectors),
        "used_pct": used_pct,
        "unused_selectors": sorted(set(unused_selectors)),
    }


def find_duplicate_declarations(css: str) -> dict[str, Any]:
    """Detect repeated properties inside rule blocks and duplicate selector blocks."""
    rules = _parse_rules(css)
    sel_counts = Counter(r["selector_group"] for r in rules)
    dup_selectors = [{"selector": s, "count": c} for s, c in sorted(sel_counts.items()) if c > 1]
    dup_props: list[dict[str, Any]] = []
    for r in rules:
        p_counts = Counter(k for k, _ in r["declarations"])
        repeated = sorted(k for k, c in p_counts.items() if c > 1)
        if repeated:
            dup_props.append({"selector": r["selector_group"], "properties": repeated})
    return {
        "duplicate_selector_count": len(dup_selectors),
        "duplicate_property_rule_count": len(dup_props),
        "duplicate_selectors": dup_selectors,
        "duplicate_properties": dup_props,
    }


def prune_unused_css(
    css: str,
    html: Any,
    safelist: list[str] | None = None,
) -> dict[str, Any]:
    """Emit pruned CSS retaining only matched and safelisted selectors."""
    tokens = extract_html_tokens(html)
    tags = set(tokens["tags"])
    classes = set(tokens["classes"])
    ids = set(tokens["ids"])
    safe = [str(p).strip() for p in (safelist or []) if str(p).strip()]
    rules = _parse_rules(css)

    kept_lines: list[str] = []
    removed_count = 0
    for r in rules:
        alive = [s for s in r["selectors"] if _selector_is_used(s, tags, classes, ids, safe)]
        removed_count += len(r["selectors"]) - len(alive)
        if not alive:
            continue
        sel_text = ", ".join(alive)
        block = f"{sel_text} {{ {r['body']} }}"
        if r["media"]:
            kept_lines.append(f"{r['media']} {{ {block} }}")
        else:
            kept_lines.append(block)

    pruned = "\n".join(kept_lines) + ("\n" if kept_lines else "")
    before_bytes = len(css.encode("utf-8"))
    after_bytes = len(pruned.encode("utf-8"))
    return {
        "bytes_before": before_bytes,
        "bytes_after": after_bytes,
        "bytes_saved": max(0, before_bytes - after_bytes),
        "removed_selectors": removed_count,
        "pruned_css": pruned,
    }


def css_usage_summary(
    css: str,
    html: Any,
    safelist: list[str] | None = None,
) -> dict[str, Any]:
    """Return compact CSS usage ratio and duplicate counts."""
    scan = scan_unused_css(css, html, safelist=safelist)
    dups = find_duplicate_declarations(css)
    return {
        "used_pct": scan["used_pct"],
        "unused_count": scan["unused_count"],
        "estimated_bytes_saved": scan["estimated_bytes_saved"],
        "duplicate_selector_count": dups["duplicate_selector_count"],
        "duplicate_property_rule_count": dups["duplicate_property_rule_count"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_html_tokens":
            res = extract_html_tokens(args["html"])
        elif tool_name == "scan_unused_css":
            res = scan_unused_css(args["css"], args["html"], safelist=args.get("safelist"))
        elif tool_name == "find_duplicate_declarations":
            res = find_duplicate_declarations(args["css"])
        elif tool_name == "prune_unused_css":
            res = prune_unused_css(args["css"], args["html"], safelist=args.get("safelist"))
        elif tool_name == "css_usage_summary":
            res = css_usage_summary(args["css"], args["html"], safelist=args.get("safelist"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline unused CSS scanner and pruner")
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
