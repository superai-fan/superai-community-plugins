"""Pure-stdlib RFC 6376 DKIM header/body canonicalizer and hash debugger."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-email-dkim-canon"

_HASH_MAP = {
    "sha256": hashlib.sha256,
    "sha1": hashlib.sha1,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "canonicalize_headers",
        "description": "Canonicalize email headers using RFC 6376 simple or relaxed mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_headers": {"type": "string"},
                "mode": {"type": "string", "enum": ["simple", "relaxed"]},
                "selected_headers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["raw_headers"],
        },
    },
    {
        "name": "canonicalize_body",
        "description": "Canonicalize an email body using RFC 6376 simple or relaxed mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "mode": {"type": "string", "enum": ["simple", "relaxed"]},
                "length_limit": {"type": "integer", "minimum": 0},
            },
            "required": ["body"],
        },
    },
    {
        "name": "compute_body_hash",
        "description": "Compute base64 DKIM bh= body hash over a canonicalized body.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "mode": {"type": "string", "enum": ["simple", "relaxed"]},
                "algorithm": {"type": "string", "enum": ["sha256", "sha1"]},
                "length_limit": {"type": "integer", "minimum": 0},
                "expected_bh": {"type": "string"},
            },
            "required": ["body"],
        },
    },
    {
        "name": "compare_body_drift",
        "description": "Compare original vs relayed bodies to detect whitespace, CRLF, or footer drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original_body": {"type": "string"},
                "relayed_body": {"type": "string"},
                "mode": {"type": "string", "enum": ["simple", "relaxed"]},
            },
            "required": ["original_body", "relayed_body"],
        },
    },
    {
        "name": "render_canon_markdown",
        "description": "Export a concise Markdown DKIM canonicalization and bh= debug card.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "raw_headers": {"type": "string"},
                "mode": {"type": "string", "enum": ["simple", "relaxed"]},
                "title": {"type": "string"},
            },
            "required": ["body"],
        },
    },
]


def _normalize_crlf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")


def _split_raw_headers(raw_headers: str) -> list[tuple[str, str]]:
    crlf = _normalize_crlf(raw_headers)
    lines = crlf.split("\r\n")
    grouped: list[str] = []
    for line in lines:
        if line == "":
            continue
        if line[0] in (" ", "\t") and grouped:
            grouped[-1] += "\r\n" + line
        else:
            grouped.append(line)
    pairs: list[tuple[str, str]] = []
    for item in grouped:
        if ":" in item:
            name, val = item.split(":", 1)
            pairs.append((name, val))
    return pairs


def canonicalize_headers(
    raw_headers: str,
    mode: str = "relaxed",
    selected_headers: list[str] | None = None,
) -> dict[str, Any]:
    """Apply RFC 6376 simple or relaxed header canonicalization."""
    if not isinstance(raw_headers, str):
        raise ValueError("raw_headers must be a string")
    if mode not in {"simple", "relaxed"}:
        raise ValueError(f"Unsupported mode: '{mode}'")
    pairs = _split_raw_headers(raw_headers)
    wanted = {str(h).strip().lower() for h in selected_headers} if selected_headers else None

    out_lines: list[str] = []
    for name, val in pairs:
        if wanted is not None and name.strip().lower() not in wanted:
            continue
        if mode == "simple":
            out_lines.append(f"{name}:{val}")
        else:
            canon_name = name.strip().lower()
            unfolded = re.sub(r"\r\n[ \t]+", " ", val)
            collapsed = re.sub(r"[ \t]+", " ", unfolded).strip(" \t")
            out_lines.append(f"{canon_name}:{collapsed}")

    canonical = "\r\n".join(out_lines) + ("\r\n" if out_lines else "")
    return {
        "mode": mode,
        "header_count": len(out_lines),
        "canonical_text": canonical,
        "byte_length": len(canonical.encode("utf-8")),
    }


def canonicalize_body(
    body: str,
    mode: str = "relaxed",
    length_limit: int | None = None,
) -> dict[str, Any]:
    """Apply RFC 6376 simple or relaxed body canonicalization."""
    if not isinstance(body, str):
        raise ValueError("body must be a string")
    if mode not in {"simple", "relaxed"}:
        raise ValueError(f"Unsupported mode: '{mode}'")

    crlf = _normalize_crlf(body)
    if mode == "simple":
        if crlf == "":
            canon = "\r\n"
        else:
            stripped = crlf
            while stripped.endswith("\r\n\r\n"):
                stripped = stripped[:-2]
            if not stripped.endswith("\r\n"):
                stripped += "\r\n"
            canon = stripped
    else:
        raw_lines = crlf.split("\r\n")
        proc = [re.sub(r"[ \t]+", " ", ln.rstrip(" \t")) for ln in raw_lines]
        while proc and proc[-1] == "":
            proc.pop()
        canon = ("\r\n".join(proc) + "\r\n") if proc else ""

    raw_bytes = canon.encode("utf-8")
    truncated = False
    if length_limit is not None:
        lim = int(length_limit)
        if lim < 0:
            raise ValueError("length_limit cannot be negative")
        if len(raw_bytes) > lim:
            raw_bytes = raw_bytes[:lim]
            truncated = True

    return {
        "mode": mode,
        "canonical_text": raw_bytes.decode("utf-8", errors="replace"),
        "byte_length": len(raw_bytes),
        "truncated": truncated,
    }


def compute_body_hash(
    body: str,
    mode: str = "relaxed",
    algorithm: str = "sha256",
    length_limit: int | None = None,
    expected_bh: str | None = None,
) -> dict[str, Any]:
    """Compute base64 DKIM bh= body hash over a canonicalized message body."""
    algo = algorithm.lower()
    if algo not in _HASH_MAP:
        raise ValueError(f"Unsupported algorithm: '{algorithm}'")
    canon = canonicalize_body(body, mode=mode, length_limit=length_limit)
    digest = _HASH_MAP[algo](canon["canonical_text"].encode("utf-8")).digest()
    bh = base64.b64encode(digest).decode("ascii")
    matches: bool | None = None
    if expected_bh is not None:
        matches = (bh == str(expected_bh).strip())
    return {
        "mode": mode,
        "algorithm": algo,
        "byte_length": canon["byte_length"],
        "bh": bh,
        "matches_expected": matches,
    }


def compare_body_drift(
    original_body: str,
    relayed_body: str,
    mode: str = "relaxed",
) -> dict[str, Any]:
    """Diff original vs relayed bodies to detect whitespace or footer drift."""
    orig_bh = compute_body_hash(original_body, mode=mode)
    relay_bh = compute_body_hash(relayed_body, mode=mode)
    orig_simp = compute_body_hash(original_body, mode="simple")
    relay_simp = compute_body_hash(relayed_body, mode="simple")

    orig_c = canonicalize_body(original_body, mode=mode)["canonical_text"].split("\r\n")
    relay_c = canonicalize_body(relayed_body, mode=mode)["canonical_text"].split("\r\n")

    diffs: list[dict[str, Any]] = []
    max_len = max(len(orig_c), len(relay_c))
    for idx in range(max_len):
        a = orig_c[idx] if idx < len(orig_c) else "<MISSING>"
        b = relay_c[idx] if idx < len(relay_c) else "<MISSING>"
        if a != b:
            diffs.append({"line": idx + 1, "original": a, "relayed": b})

    if orig_bh["bh"] == relay_bh["bh"]:
        diagnosis = "no_drift_in_selected_mode"
    elif len(relay_c) > len(orig_c) and relay_c[:len(orig_c) - 1] == orig_c[:len(orig_c) - 1]:
        diagnosis = "footer_or_lines_appended"
    elif orig_simp["bh"] != relay_simp["bh"] and mode == "relaxed":
        diagnosis = "content_modified"
    else:
        diagnosis = "whitespace_or_line_ending_drift"

    return {
        "mode": mode,
        "bh_match": orig_bh["bh"] == relay_bh["bh"],
        "simple_bh_match": orig_simp["bh"] == relay_simp["bh"],
        "original_bh": orig_bh["bh"],
        "relayed_bh": relay_bh["bh"],
        "diagnosis": diagnosis,
        "diff_count": len(diffs),
        "diffs": diffs[:20],
    }


def render_canon_markdown(
    body: str,
    raw_headers: str = "",
    mode: str = "relaxed",
    title: str = "DKIM Canonicalization Report",
) -> dict[str, Any]:
    """Export a concise Markdown DKIM canonicalization and bh= debug summary."""
    bh_info = compute_body_hash(body, mode=mode)
    lines = [
        f"# {title}",
        "",
        f"- Mode: `{mode}` | Algorithm: `{bh_info['algorithm']}` | Body Bytes: {bh_info['byte_length']}",
        f"- `bh={bh_info['bh']}`",
    ]
    if raw_headers:
        hdr = canonicalize_headers(raw_headers, mode=mode)
        lines.append(f"- Headers Canonicalized: {hdr['header_count']} ({hdr['byte_length']} bytes)")
    return {"format": "markdown", "content": "\n".join(lines), "bh": bh_info["bh"]}


_HANDLERS = {
    "canonicalize_headers": canonicalize_headers,
    "canonicalize_body": canonicalize_body,
    "compute_body_hash": compute_body_hash,
    "compare_body_drift": compare_body_drift,
    "render_canon_markdown": render_canon_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RFC 6376 DKIM header/body canonicalizer")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
