"""Offline RFC 9110 HTTP content-negotiation solver (Accept, Accept-Language, Accept-Encoding)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-http-accept-negot"

_QVALUE_RE = re.compile(r"^(?:0(?:\.\d{0,3})?|1(?:\.0{0,3})?)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_accept_list",
        "description": "Parse a weighted HTTP Accept/Accept-Language/Accept-Encoding header into sorted tokens and q-values.",
        "inputSchema": {
            "type": "object",
            "properties": {"header": {"type": "string"}},
            "required": ["header"],
        },
    },
    {
        "name": "negotiate_media_type",
        "description": "Select the best offered media type for an HTTP Accept header using RFC 9110 specificity rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
                "offered": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["header", "offered"],
        },
    },
    {
        "name": "negotiate_language",
        "description": "Select the best offered BCP 47 locale for an Accept-Language header with prefix matching.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
                "offered": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["header", "offered"],
        },
    },
    {
        "name": "negotiate_encoding",
        "description": "Select the best offered compression encoding for Accept-Encoding with q=0 exclusion handling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
                "offered": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["header", "offered"],
        },
    },
    {
        "name": "negotiate_all",
        "description": "Evaluate combined media-type, language, and encoding negotiation and return a 200 or 406 decision.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "accept": {"type": "string"},
                "accept_language": {"type": "string"},
                "accept_encoding": {"type": "string"},
                "offered_media": {"type": "array", "items": {"type": "string"}},
                "offered_languages": {"type": "array", "items": {"type": "string"}},
                "offered_encodings": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
]


def _parse_weighted_header(header: str) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    for pos, raw_part in enumerate(header.split(",")):
        part = raw_part.strip()
        if not part:
            continue
        segments = [s.strip() for s in part.split(";") if s.strip()]
        value = segments[0].lower()
        q = 1.0
        params: dict[str, str] = {}
        for seg in segments[1:]:
            if "=" not in seg:
                warnings.append(f"Malformed parameter '{seg}' in '{part}'.")
                continue
            k, v = seg.split("=", 1)
            key = k.strip().lower()
            val = v.strip().strip('"')
            if key == "q":
                if not _QVALUE_RE.match(val):
                    warnings.append(f"Invalid q-value '{val}' for '{value}'; clamped/defaulted.")
                    try:
                        q = max(0.0, min(1.0, float(val)))
                    except ValueError:
                        q = 0.0
                else:
                    q = float(val)
                break
            params[key] = val.lower()
        items.append({"value": value, "q": round(q, 3), "params": params, "order": pos})
    return items, warnings


def _media_parts(media: str) -> tuple[str, str, dict[str, str]]:
    segs = [s.strip() for s in media.split(";") if s.strip()]
    base = segs[0].lower() if segs else ""
    if "/" not in base:
        return base, "", {}
    m_type, m_sub = base.split("/", 1)
    params: dict[str, str] = {}
    for seg in segs[1:]:
        if "=" in seg:
            k, v = seg.split("=", 1)
            params[k.strip().lower()] = v.strip().strip('"').lower()
    return m_type.strip(), m_sub.strip(), params


def _score_media_match(offered: str, candidate: dict[str, Any]) -> tuple[int, float] | None:
    o_type, o_sub, o_params = _media_parts(offered)
    c_type, c_sub, _ = _media_parts(candidate["value"])
    c_params = candidate["params"]
    if not o_type or not o_sub or not c_type or not c_sub:
        return None
    if c_type == "*" and c_sub == "*":
        spec = 1
    elif c_type == o_type and c_sub == "*":
        spec = 2
    elif c_type == o_type and c_sub == o_sub:
        spec = 3
    else:
        return None

    for pk, pv in c_params.items():
        if o_params.get(pk) != pv:
            return None
        spec += 1
    return (spec, candidate["q"])


def _parse_accept_list(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    items, warnings = _parse_weighted_header(header)
    ranked = sorted(items, key=lambda x: (-x["q"], x["order"]))
    return {
        "count": len(ranked),
        "items": ranked,
        "warnings": warnings,
    }


def _negotiate_media_type(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    offered = args.get("offered")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    if not isinstance(offered, list) or not all(isinstance(x, str) for x in offered):
        raise ValueError("offered must be a list of strings")
    items, warnings = _parse_weighted_header(header)
    if not items:
        return {
            "selected": offered[0] if offered else None,
            "status_code": 200 if offered else 406,
            "rankings": [],
            "warnings": warnings,
        }

    rankings: list[dict[str, Any]] = []
    for idx, off in enumerate(offered):
        best_spec = -1
        best_q = -1.0
        matched_rule = None
        for cand in items:
            scored = _score_media_match(off, cand)
            if scored is None:
                continue
            spec, q = scored
            if spec > best_spec or (spec == best_spec and q > best_q):
                best_spec = spec
                best_q = q
                matched_rule = cand["value"]
        if best_spec < 0:
            rankings.append({"offered": off, "q": 0.0, "specificity": 0, "matched": None, "accepted": False, "order": idx})
        else:
            rankings.append({"offered": off, "q": best_q, "specificity": best_spec, "matched": matched_rule, "accepted": best_q > 0.0, "order": idx})

    accepted = [r for r in rankings if r["accepted"]]
    accepted.sort(key=lambda r: (-r["q"], -r["specificity"], r["order"]))
    selected = accepted[0]["offered"] if accepted else None
    return {
        "selected": selected,
        "status_code": 200 if selected else 406,
        "rankings": rankings,
        "warnings": warnings,
    }


def _score_lang_match(offered: str, range_val: str) -> int:
    off = offered.strip().lower()
    rng = range_val.strip().lower()
    if rng == "*":
        return 1
    if off == rng:
        return 100 + len(rng)
    if off.startswith(rng + "-"):
        return 50 + len(rng)
    if rng.startswith(off + "-"):
        return 20 + len(off)
    return 0


def _negotiate_language(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    offered = args.get("offered")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    if not isinstance(offered, list) or not all(isinstance(x, str) for x in offered):
        raise ValueError("offered must be a list of strings")
    items, warnings = _parse_weighted_header(header)
    if not items:
        return {"selected": offered[0] if offered else None, "status_code": 200 if offered else 406, "rankings": [], "warnings": warnings}

    rankings: list[dict[str, Any]] = []
    for idx, off in enumerate(offered):
        best_spec = 0
        best_q = 0.0
        matched_rule = None
        for cand in items:
            spec = _score_lang_match(off, cand["value"])
            if spec == 0:
                continue
            if spec > best_spec or (spec == best_spec and cand["q"] > best_q):
                best_spec = spec
                best_q = cand["q"]
                matched_rule = cand["value"]
        rankings.append({"offered": off, "q": best_q, "specificity": best_spec, "matched": matched_rule, "accepted": best_spec > 0 and best_q > 0.0, "order": idx})

    accepted = [r for r in rankings if r["accepted"]]
    accepted.sort(key=lambda r: (-r["q"], -r["specificity"], r["order"]))
    selected = accepted[0]["offered"] if accepted else None
    return {
        "selected": selected,
        "status_code": 200 if selected else 406,
        "rankings": rankings,
        "warnings": warnings,
    }


def _negotiate_encoding(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    offered = args.get("offered")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    if not isinstance(offered, list) or not all(isinstance(x, str) for x in offered):
        raise ValueError("offered must be a list of strings")
    items, warnings = _parse_weighted_header(header)
    by_name = {it["value"]: it["q"] for it in items}
    wildcard_q = by_name.get("*")

    rankings: list[dict[str, Any]] = []
    for idx, off in enumerate(offered):
        low = off.strip().lower()
        if low in by_name:
            q = by_name[low]
            matched = low
        elif wildcard_q is not None:
            q = wildcard_q
            matched = "*"
        elif low == "identity":
            q = 0.001
            matched = "implicit-identity"
        else:
            q = 0.0
            matched = None
        rankings.append({"offered": off, "q": q, "matched": matched, "accepted": q > 0.0, "order": idx})

    accepted = [r for r in rankings if r["accepted"]]
    accepted.sort(key=lambda r: (-r["q"], r["order"]))
    selected = accepted[0]["offered"] if accepted else None
    return {
        "selected": selected,
        "status_code": 200 if selected else 406,
        "rankings": rankings,
        "warnings": warnings,
    }


def _negotiate_all(args: dict[str, Any]) -> dict[str, Any]:
    selected: dict[str, str | None] = {}
    details: dict[str, Any] = {}
    failed_axes: list[str] = []

    if "offered_media" in args:
        res = _negotiate_media_type({"header": args.get("accept", "*/*"), "offered": args["offered_media"]})
        selected["media_type"] = res["selected"]
        details["media_type"] = res
        if res["status_code"] == 406:
            failed_axes.append("Accept")
    if "offered_languages" in args:
        res = _negotiate_language({"header": args.get("accept_language", "*"), "offered": args["offered_languages"]})
        selected["language"] = res["selected"]
        details["language"] = res
        if res["status_code"] == 406:
            failed_axes.append("Accept-Language")
    if "offered_encodings" in args:
        res = _negotiate_encoding({"header": args.get("accept_encoding", "identity"), "offered": args["offered_encodings"]})
        selected["encoding"] = res["selected"]
        details["encoding"] = res
        if res["status_code"] == 406:
            failed_axes.append("Accept-Encoding")

    return {
        "status_code": 406 if failed_axes else 200,
        "selected": selected,
        "failed_axes": failed_axes,
        "details": details,
    }


_HANDLERS = {
    "parse_accept_list": _parse_accept_list,
    "negotiate_media_type": _negotiate_media_type,
    "negotiate_language": _negotiate_language,
    "negotiate_encoding": _negotiate_encoding,
    "negotiate_all": _negotiate_all,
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
    parser = argparse.ArgumentParser(description="Offline RFC 9110 HTTP content-negotiation solver.")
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
