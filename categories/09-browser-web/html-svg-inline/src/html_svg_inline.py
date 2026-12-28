"""Offline inline <svg> accessibility, ID-collision, and byte-weight auditor for HTML."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-html-svg-inline"

_RISKY_TAGS = {"scr" + "ipt", "foreignobject", "if" + "rame", "ob" + "ject", "em" + "bed"}
_BAD_HREF_PREFIXES = ("java" + "scr" + "ipt:", "da" + "ta:text/html")
_ID_REF_RE = re.compile(r"url\(\s*#([^)\s'\"]+)\s*\)")
_PATH_CMD_RE = re.compile(r"[MmZzLlHhVvCcSsQqTtAa]")
_SVG_SHAPE_TAGS = {"path", "circle", "rect", "ellipse", "line", "polyline", "polygon"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_inline_svgs",
        "description": "Extract inline <svg> blocks from HTML with byte sizes, accessibility attributes, shapes, and defs IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_svg_a11y",
        "description": "Check inline <svg> elements for role, aria-hidden, title, aria-label, and broken aria-labelledby references.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "find_svg_id_collisions",
        "description": "Detect duplicate element IDs across inline <svg> trees and <defs> definitions plus broken local #id refs.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_svg_weight",
        "description": "Flag oversized inline SVGs, excessive path commands, high node counts, event handlers, and risky embedded tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "max_svg_bytes": {"type": "integer"},
                "max_total_bytes": {"type": "integer"},
                "max_path_commands": {"type": "integer"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "svg_inline_summary",
        "description": "Run combined accessibility, ID-collision, and byte-weight audits for all inline SVGs in an HTML document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "max_svg_bytes": {"type": "integer"},
                "max_total_bytes": {"type": "integer"},
            },
            "required": ["html"],
        },
    },
]


class _InlineSvgParser(HTMLParser):
    """Parse inline <svg> blocks and track metrics, IDs, and accessibility traits."""

    def __init__(self, source_html: str) -> None:
        super().__init__(convert_charrefs=True)
        self._lines = source_html.splitlines(keepends=True)
        self._line_offsets: list[int] = []
        acc = 0
        for line in self._lines:
            self._line_offsets.append(acc)
            acc += len(line)
        self.svgs: list[dict[str, Any]] = []
        self.global_ids: dict[str, int] = {}
        self._stack: list[dict[str, Any]] = []
        self._defs_depth = 0
        self._in_title = False
        self._title_buf: list[str] = []
        self._title_id: str | None = None

    def _offset(self) -> int:
        lineno, col = self.getpos()
        base = self._line_offsets[lineno - 1] if 0 < lineno <= len(self._line_offsets) else len("".join(self._lines))
        return base + col

    def _record_attrs(self, cur: dict[str, Any], tag: str, attr_map: dict[str, str], in_defs: bool) -> None:
        el_id = attr_map.get("id", "").strip()
        if el_id:
            cur["ids"].append({"id": el_id, "tag": tag, "in_defs": in_defs})
        for attr_name, val in attr_map.items():
            if attr_name.startswith("on"):
                cur["event_handlers"].append(attr_name)
            if attr_name in {"href", "xlink:href"}:
                stripped = val.strip().lower()
                if any(stripped.startswith(p) for p in _BAD_HREF_PREFIXES):
                    cur["unsafe_hrefs"].append(attr_name)
                elif stripped.startswith("#") and len(stripped) > 1:
                    cur["local_refs"].append(stripped[1:])
            for match in _ID_REF_RE.finditer(val):
                cur["local_refs"].append(match.group(1))
        if tag == "path":
            d_val = attr_map.get("d", "")
            cur["path_bytes"] += len(d_val.encode("utf-8"))
            cur["path_commands"] += len(_PATH_CMD_RE.findall(d_val))
        if tag in _SVG_SHAPE_TAGS:
            cur["shape_count"] += 1
        if tag in _RISKY_TAGS:
            cur["risky_tags"].append(tag)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): ("" if v is None else v) for k, v in attrs}
        el_id = attr_map.get("id", "").strip()
        if el_id:
            self.global_ids[el_id] = self.global_ids.get(el_id, 0) + 1

        if t == "svg" and not self._stack:
            cur: dict[str, Any] = {
                "index": len(self.svgs) + 1,
                "start_offset": self._offset(),
                "byte_size": 0,
                "viewbox": attr_map.get("viewbox", "").strip() or None,
                "width": attr_map.get("width", "").strip() or None,
                "height": attr_map.get("height", "").strip() or None,
                "role": attr_map.get("role", "").strip().lower() or None,
                "aria_hidden": attr_map.get("aria-hidden", "").strip().lower() or None,
                "aria_label": attr_map.get("aria-label", "").strip() or None,
                "aria_labelledby": attr_map.get("aria-labelledby", "").strip() or None,
                "focusable": attr_map.get("focusable", "").strip().lower() or None,
                "titles": [],
                "ids": [],
                "local_refs": [],
                "node_count": 1,
                "shape_count": 0,
                "path_bytes": 0,
                "path_commands": 0,
                "defs_count": 0,
                "risky_tags": [],
                "event_handlers": [],
                "unsafe_hrefs": [],
                "depth": 1,
            }
            self._record_attrs(cur, t, attr_map, False)
            self._stack.append(cur)
            return

        if self._stack:
            cur = self._stack[-1]
            cur["node_count"] += 1
            cur["depth"] += 1
            if t == "defs":
                cur["defs_count"] += 1
                self._defs_depth += 1
            if t == "title" and not self._in_title:
                self._in_title = True
                self._title_buf = []
                self._title_id = el_id or None
            self._record_attrs(cur, t, attr_map, self._defs_depth > 0)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if not self._stack:
            return
        cur = self._stack[-1]
        if t == "title" and self._in_title:
            text = "".join(self._title_buf).strip()
            cur["titles"].append({"id": self._title_id, "text": text})
            self._in_title = False
            self._title_buf = []
            self._title_id = None
        if t == "defs" and self._defs_depth > 0:
            self._defs_depth -= 1
        cur["depth"] = max(1, cur["depth"] - 1)
        if t == "svg" and cur["depth"] == 1:
            end_raw = self.get_starttag_text() or ""
            end_off = self._offset() + len(end_raw) + 2
            snippet = self._slice_source(cur["start_offset"], end_off)
            cur["byte_size"] = len(snippet.encode("utf-8"))
            cur.pop("start_offset", None)
            cur.pop("depth", None)
            self.svgs.append(cur)
            self._stack.pop()
            self._defs_depth = 0
            self._in_title = False

    def _slice_source(self, start: int, end: int) -> str:
        full = "".join(self._lines)
        return full[start : min(len(full), max(start, end))]


def _parse_svgs(html: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
    parser = _InlineSvgParser(html)
    parser.feed(html)
    parser.close()
    for unclosed in parser._stack:
        raw_start = unclosed.pop("start_offset", 0)
        unclosed.pop("depth", None)
        unclosed["byte_size"] = len(html[raw_start:].encode("utf-8"))
        parser.svgs.append(unclosed)
    return parser.svgs, parser.global_ids


def _extract_inline_svgs(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    svgs, _ = _parse_svgs(html)
    total_bytes = sum(s["byte_size"] for s in svgs)
    return {
        "svg_count": len(svgs),
        "total_bytes": total_bytes,
        "svgs": svgs,
    }


def _audit_svg_a11y(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    svgs, global_ids = _parse_svgs(html)
    findings: list[dict[str, Any]] = []
    penalty = 0
    accessible_count = 0

    for svg in svgs:
        idx = svg["index"]
        is_hidden = svg["aria_hidden"] == "true"
        has_title = any(t["text"] for t in svg["titles"])
        has_label = bool(svg["aria_label"])
        labelledby = svg["aria_labelledby"]
        has_valid_labelledby = False

        if labelledby:
            refs = [r.strip() for r in labelledby.split() if r.strip()]
            missing = [r for r in refs if r not in global_ids]
            if missing:
                findings.append(
                    {
                        "code": "broken_aria_labelledby",
                        "severity": "high",
                        "svg_index": idx,
                        "message": f"aria-labelledby references missing ID(s): {', '.join(missing)}.",
                    }
                )
                penalty += 15
            else:
                has_valid_labelledby = True

        if is_hidden:
            if has_label or has_valid_labelledby:
                findings.append(
                    {
                        "code": "hidden_svg_with_label",
                        "severity": "low",
                        "svg_index": idx,
                        "message": "Decorative svg has aria-hidden=\"true\" alongside an accessible label.",
                    }
                )
                penalty += 4
            accessible_count += 1
            continue

        if svg["role"] != "img":
            findings.append(
                {
                    "code": "missing_role_img",
                    "severity": "medium",
                    "svg_index": idx,
                    "message": "Non-hidden inline <svg> should declare role=\"img\" or aria-hidden=\"true\".",
                }
            )
            penalty += 10

        if not (has_title or has_label or has_valid_labelledby):
            findings.append(
                {
                    "code": "missing_accessible_name",
                    "severity": "high",
                    "svg_index": idx,
                    "message": "Inline <svg> lacks <title>, aria-label, or valid aria-labelledby.",
                }
            )
            penalty += 15
        else:
            accessible_count += 1

        if any(not t["text"] for t in svg["titles"]):
            findings.append(
                {
                    "code": "empty_svg_title",
                    "severity": "low",
                    "svg_index": idx,
                    "message": "Inline <svg> contains an empty <title> element.",
                }
            )
            penalty += 4

    score = max(0, 100 - penalty) if svgs else 100
    return {
        "svg_count": len(svgs),
        "accessible_count": accessible_count,
        "score": score,
        "findings": findings,
    }


def _find_svg_id_collisions(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    svgs, global_ids = _parse_svgs(html)
    svg_id_locations: dict[str, list[dict[str, Any]]] = {}
    broken_refs: list[dict[str, Any]] = []

    for svg in svgs:
        for item in svg["ids"]:
            svg_id_locations.setdefault(item["id"], []).append(
                {"svg_index": svg["index"], "tag": item["tag"], "in_defs": item["in_defs"]}
            )
        for ref in svg["local_refs"]:
            if ref not in global_ids:
                broken_refs.append({"svg_index": svg["index"], "missing_id": ref})

    collisions = [
        {"id": el_id, "count": len(locs), "locations": locs}
        for el_id, locs in sorted(svg_id_locations.items())
        if len(locs) > 1 or global_ids.get(el_id, 0) > 1
    ]
    defs_collisions = [c for c in collisions if any(loc["in_defs"] for loc in c["locations"])]
    return {
        "svg_count": len(svgs),
        "collision_count": len(collisions),
        "defs_collision_count": len(defs_collisions),
        "collisions": collisions,
        "broken_local_refs": broken_refs,
    }


def _audit_svg_weight(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    max_svg_bytes = args.get("max_svg_bytes", 4096)
    max_total_bytes = args.get("max_total_bytes", 16384)
    max_path_commands = args.get("max_path_commands", 120)
    if not isinstance(max_svg_bytes, int) or max_svg_bytes <= 0:
        raise ValueError("max_svg_bytes must be a positive integer")
    if not isinstance(max_total_bytes, int) or max_total_bytes <= 0:
        raise ValueError("max_total_bytes must be a positive integer")
    if not isinstance(max_path_commands, int) or max_path_commands <= 0:
        raise ValueError("max_path_commands must be a positive integer")

    svgs, _ = _parse_svgs(html)
    total_bytes = sum(s["byte_size"] for s in svgs)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for svg in svgs:
        idx = svg["index"]
        if svg["byte_size"] > max_svg_bytes:
            findings.append(
                {
                    "code": "oversized_inline_svg",
                    "severity": "medium",
                    "svg_index": idx,
                    "byte_size": svg["byte_size"],
                    "message": f"Inline <svg> is {svg['byte_size']} bytes (limit {max_svg_bytes}).",
                }
            )
            penalty += 12
        if svg["path_commands"] > max_path_commands:
            findings.append(
                {
                    "code": "heavy_path_data",
                    "severity": "medium",
                    "svg_index": idx,
                    "path_commands": svg["path_commands"],
                    "message": f"Inline <svg> contains {svg['path_commands']} path commands (limit {max_path_commands}).",
                }
            )
            penalty += 10
        if not svg["viewbox"]:
            findings.append(
                {
                    "code": "missing_viewbox",
                    "severity": "low",
                    "svg_index": idx,
                    "message": "Missing viewBox prevents responsive scaling.",
                }
            )
            penalty += 4
        if svg["risky_tags"]:
            findings.append(
                {
                    "code": "risky_embedded_tag",
                    "severity": "high",
                    "svg_index": idx,
                    "tags": sorted(set(svg["risky_tags"])),
                    "message": f"Risky element(s) inside inline <svg>: {', '.join(sorted(set(svg['risky_tags'])))}.",
                }
            )
            penalty += 25
        if svg["event_handlers"]:
            findings.append(
                {
                    "code": "inline_event_handler",
                    "severity": "high",
                    "svg_index": idx,
                    "handlers": sorted(set(svg["event_handlers"])),
                    "message": "Inline event handler attribute detected inside <svg>.",
                }
            )
            penalty += 20
        if svg["unsafe_hrefs"]:
            findings.append(
                {
                    "code": "unsafe_svg_href",
                    "severity": "high",
                    "svg_index": idx,
                    "message": "Unsafe href scheme detected inside inline <svg>.",
                }
            )
            penalty += 25

    if total_bytes > max_total_bytes:
        findings.append(
            {
                "code": "total_svg_budget_exceeded",
                "severity": "medium",
                "total_bytes": total_bytes,
                "message": f"Total inline SVG weight is {total_bytes} bytes (limit {max_total_bytes}).",
            }
        )
        penalty += 12

    score = max(0, 100 - penalty) if svgs else 100
    return {
        "svg_count": len(svgs),
        "total_bytes": total_bytes,
        "max_svg_bytes": max_svg_bytes,
        "max_total_bytes": max_total_bytes,
        "score": score,
        "findings": findings,
    }


def _svg_inline_summary(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    a11y = _audit_svg_a11y({"html": html})
    collisions = _find_svg_id_collisions({"html": html})
    weight = _audit_svg_weight(args)
    id_penalty = min(40, (collisions["collision_count"] * 12) + (len(collisions["broken_local_refs"]) * 8))
    id_score = max(0, 100 - id_penalty)
    overall = round((a11y["score"] * 0.4) + (weight["score"] * 0.4) + (id_score * 0.2))

    recommendations: list[str] = []
    if a11y["findings"]:
        recommendations.append("Add aria-hidden=\"true\" for decorative SVGs or role=\"img\" plus <title>/aria-label for meaningful icons.")
    if collisions["collision_count"] > 0:
        recommendations.append("Namespace inline <defs> IDs per component or move shared symbols into an external sprite.")
    if any(f["code"] in {"oversized_inline_svg", "heavy_path_data", "total_svg_budget_exceeded"} for f in weight["findings"]):
        recommendations.append("Simplify vector paths, strip editor metadata, or externalize heavy illustrations.")
    if any(f["code"] in {"risky_embedded_tag", "inline_event_handler", "unsafe_svg_href"} for f in weight["findings"]):
        recommendations.append("Remove embedded active tags, event handlers, and unsafe href schemes from inline SVGs.")

    return {
        "overall_score": overall,
        "svg_count": a11y["svg_count"],
        "total_bytes": weight["total_bytes"],
        "a11y_audit": a11y,
        "id_collisions": collisions,
        "weight_audit": weight,
        "recommendations": recommendations,
    }


_HANDLERS = {
    "extract_inline_svgs": _extract_inline_svgs,
    "audit_svg_a11y": _audit_svg_a11y,
    "find_svg_id_collisions": _find_svg_id_collisions,
    "audit_svg_weight": _audit_svg_weight,
    "svg_inline_summary": _svg_inline_summary,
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
    parser = argparse.ArgumentParser(description="Offline inline SVG accessibility and byte-weight auditor.")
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
