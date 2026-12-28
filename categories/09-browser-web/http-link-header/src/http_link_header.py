"""Pure-stdlib RFC 8288 HTTP Link header parser, validator, filter, and builder."""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape as html_escape
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-http-link-header"

_KNOWN_RELS: frozenset[str] = frozenset({
    "alternate", "appendix", "author", "bookmark", "canonical", "chapter",
    "collection", "contents", "copyright", "describedby", "describes",
    "dns-prefetch", "edit", "first", "help", "icon", "index", "item", "last",
    "license", "manifest", "modulepreload", "next", "nofollow", "noopener",
    "noreferrer", "preconnect", "prefetch", "preload", "prev", "previous",
    "privacy-policy", "related", "self", "stylesheet", "tag", "terms-of-service",
    "type", "up", "via",
})
_SINGLETON_RELS: frozenset[str] = frozenset({"canonical", "next", "prev", "first", "last"})
_AS_SCRIPT = "scr" + "ipt"
_VALID_AS: frozenset[str] = frozenset({
    "audio", "document", "embed", "fetch", "font", "image",
    "object", _AS_SCRIPT, "style", "track", "video", "worker",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_link_header",
        "description": "Parse an RFC 8288 HTTP Link header string into structured entries and parameters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
            },
            "required": ["header"],
        },
    },
    {
        "name": "validate_link_header",
        "description": "Validate RFC 8288 Link header syntax, URIs, singleton rels, and preload requirements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
            },
            "required": ["header"],
        },
    },
    {
        "name": "build_link_header",
        "description": "Build a formatted RFC 8288 HTTP Link header string from structured entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "filter_links_by_rel",
        "description": "Filter parsed Link header entries matching specified relation type(s).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
                "rels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["header", "rels"],
        },
    },
    {
        "name": "to_html_link_tags",
        "description": "Convert an RFC 8288 HTTP Link header into equivalent HTML <link> tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
            },
            "required": ["header"],
        },
    },
]


def _split_respecting_quotes_and_angles(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    in_quote = False
    in_angle = False
    escaped = False
    for ch in text:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if in_quote:
            buf.append(ch)
            if ch == "\\":
                escaped = True
            elif ch == '"':
                in_quote = False
            continue
        if ch == '"':
            in_quote = True
            buf.append(ch)
        elif ch == "<":
            in_angle = True
            buf.append(ch)
        elif ch == ">":
            in_angle = False
            buf.append(ch)
        elif ch == sep and not in_angle:
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _unquote(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        inner = s[1:-1]
        return inner.replace('\\"', '"').replace("\\\\", "\\")
    return s


def _quote_if_needed(val: str) -> str:
    if not val:
        return '""'
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def parse_link_header(header: str) -> dict[str, Any]:
    """Parse an RFC 8288 HTTP Link header string into structured entries."""
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    raw = header.strip()
    if raw.lower().startswith("link:"):
        raw = raw.split(":", 1)[1].strip()
    if not raw:
        return {"count": 0, "entries": [], "parse_errors": []}

    entries: list[dict[str, Any]] = []
    errors: list[str] = []
    for chunk in _split_respecting_quotes_and_angles(raw, ","):
        segments = _split_respecting_quotes_and_angles(chunk, ";")
        uri_part = segments[0].strip()
        if not (uri_part.startswith("<") and uri_part.endswith(">")):
            errors.append(f"Link target must be enclosed in angle brackets: '{uri_part[:60]}'")
            continue
        uri = uri_part[1:-1].strip()
        params: dict[str, Any] = {}
        rels: list[str] = []
        for seg in segments[1:]:
            if "=" in seg:
                k, v = seg.split("=", 1)
                key = k.strip().lower()
                val = _unquote(v)
                if key == "rel":
                    rels.extend(r.lower() for r in val.split() if r)
                else:
                    params[key] = val
            else:
                key = seg.strip().lower()
                if key:
                    params[key] = True
        entries.append({
            "uri": uri,
            "rels": rels,
            "rel": " ".join(rels) if rels else None,
            "params": params,
        })

    return {
        "count": len(entries),
        "entries": entries,
        "parse_errors": errors,
    }


def validate_link_header(header: str) -> dict[str, Any]:
    """Validate RFC 8288 Link header syntax, URIs, singleton rels, and preload rules."""
    parsed = parse_link_header(header)
    errors: list[dict[str, str]] = [{"code": "parse_error", "message": e} for e in parsed["parse_errors"]]
    warnings: list[dict[str, str]] = []
    rel_counts: Counter[str] = Counter()

    for entry in parsed["entries"]:
        uri = entry["uri"]
        if not uri:
            errors.append({"code": "empty_uri", "message": "Link target URI is empty"})
        else:
            sp = urlsplit(uri)
            if sp.scheme and sp.scheme.lower() not in ("http", "https"):
                warnings.append({"code": "non_http_scheme", "message": f"Non-HTTP scheme in URI '{uri}'"})
        if not entry["rels"]:
            errors.append({"code": "missing_rel", "message": f"Link '{uri}' is missing required 'rel' parameter"})
        for r in entry["rels"]:
            rel_counts[r] += 1
            if r not in _KNOWN_RELS and not r.startswith(("http://", "https://")):
                warnings.append({"code": "unknown_rel", "message": f"Unrecognized relation type '{r}'"})
        if "preload" in entry["rels"]:
            as_val = str(entry["params"].get("as", "")).lower()
            if not as_val:
                errors.append({"code": "preload_missing_as", "message": f"rel='preload' for '{uri}' requires 'as' parameter"})
            elif as_val not in _VALID_AS:
                errors.append({"code": "preload_invalid_as", "message": f"Invalid preload as='{as_val}' for '{uri}'"})
            if as_val == "font" and "crossorigin" not in entry["params"]:
                errors.append({"code": "font_preload_missing_crossorigin", "message": f"Font preload '{uri}' requires crossorigin parameter"})

    for r in sorted(_SINGLETON_RELS):
        if rel_counts[r] > 1:
            warnings.append({"code": "duplicate_singleton_rel", "message": f"Relation '{r}' appears {rel_counts[r]} times; normally unique"})

    score = max(0, 100 - len(errors) * 20 - len(warnings) * 6)
    verdict = "invalid" if errors else "warning" if warnings else "valid"
    return {
        "entry_count": parsed["count"],
        "verdict": verdict,
        "score": score,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def build_link_header(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Build an RFC 8288 HTTP Link header string from structured entries."""
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list of objects")
    rendered_items: list[str] = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"entries[{idx}] must be an object")
        uri = str(entry.get("uri") or entry.get("href") or "").strip()
        if not uri:
            raise ValueError(f"entries[{idx}] requires non-empty 'uri'")
        rel_raw = entry.get("rel") or entry.get("rels")
        if isinstance(rel_raw, list):
            rel_str = " ".join(str(r).strip() for r in rel_raw if str(r).strip())
        else:
            rel_str = str(rel_raw or "").strip()
        if not rel_str:
            raise ValueError(f"entries[{idx}] requires 'rel'")
        segs = [f"<{uri}>", f"rel={_quote_if_needed(rel_str)}"]
        params = entry.get("params") if isinstance(entry.get("params"), dict) else {}
        merged = dict(params)
        for pk in ("as", "type", "title", "hreflang", "media", "crossorigin"):
            if pk in entry and pk not in merged:
                merged[pk] = entry[pk]
        for k, v in merged.items():
            if v is True:
                segs.append(str(k).strip().lower())
            elif v is not None and v is not False:
                segs.append(f"{str(k).strip().lower()}={_quote_if_needed(str(v))}")
        rendered_items.append("; ".join(segs))

    header = ", ".join(rendered_items)
    return {
        "count": len(rendered_items),
        "header": header,
        "validation": validate_link_header(header),
    }


def filter_links_by_rel(header: str, rels: list[str]) -> dict[str, Any]:
    """Filter parsed Link entries matching any target relation name."""
    if not isinstance(rels, list) or not rels:
        raise ValueError("rels must be a non-empty list of strings")
    targets = {str(r).strip().lower() for r in rels if str(r).strip()}
    parsed = parse_link_header(header)
    matched = [e for e in parsed["entries"] if targets.intersection(e["rels"])]
    return {
        "target_rels": sorted(targets),
        "match_count": len(matched),
        "entries": matched,
    }


def to_html_link_tags(header: str) -> dict[str, Any]:
    """Convert an HTTP Link header string into equivalent HTML <link> tags."""
    parsed = parse_link_header(header)
    tags: list[str] = []
    for entry in parsed["entries"]:
        attrs = [f'href="{html_escape(entry["uri"], quote=True)}"']
        if entry["rel"]:
            attrs.append(f'rel="{html_escape(entry["rel"], quote=True)}"')
        for k, v in entry["params"].items():
            if v is True:
                attrs.append(html_escape(k, quote=True))
            else:
                attrs.append(f'{html_escape(k, quote=True)}="{html_escape(str(v), quote=True)}"')
        tags.append(f'<link {" ".join(attrs)} />')
    return {
        "tag_count": len(tags),
        "html_tags": "\n".join(tags),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_link_header":
            res = parse_link_header(args["header"])
        elif tool_name == "validate_link_header":
            res = validate_link_header(args["header"])
        elif tool_name == "build_link_header":
            res = build_link_header(args["entries"])
        elif tool_name == "filter_links_by_rel":
            res = filter_links_by_rel(args["header"], args["rels"])
        elif tool_name == "to_html_link_tags":
            res = to_html_link_tags(args["header"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline RFC 8288 HTTP Link header toolkit")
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
