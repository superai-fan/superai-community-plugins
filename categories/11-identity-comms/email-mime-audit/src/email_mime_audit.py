"""Pure-stdlib RFC 2045/2046 MIME message structure and attachment safety auditor."""

from __future__ import annotations

import argparse
import email.parser
import json
import re
import sys
from email.message import Message
from typing import Any

PLUGIN_ID = "superai-email-mime-audit"

DEFAULT_RISKY_EXTS = frozenset({
    ".exe", ".bat", ".cmd", ".com", ".scr", ".pif", ".vbs", ".vbe",
    ".js", ".jse", ".wsf", ".ps1", ".hta", ".msi", ".dll", ".jar", ".lnk", ".iso",
})
_DECOY_EXTS = frozenset({".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".jpg", ".jpeg", ".png", ".zip"})
_EXT_MIME_HINTS: dict[str, tuple[str, ...]] = {
    ".pdf": ("application/pdf",),
    ".png": ("image/png",),
    ".jpg": ("image/jpeg",),
    ".jpeg": ("image/jpeg",),
    ".gif": ("image/gif",),
    ".txt": ("text/plain",),
    ".csv": ("text/csv", "text/plain"),
    ".zip": ("application/zip", "application/x-zip-compressed"),
}
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_TAG = "<" + "script"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_mime_tree",
        "description": "Parse an RFC 2045/2046 MIME email string into a structured multipart tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_mime": {"type": "string"},
            },
            "required": ["raw_mime"],
        },
    },
    {
        "name": "audit_attachments",
        "description": "Inspect MIME attachments for risky extensions, double extensions, and size limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_mime": {"type": "string"},
                "blocked_extensions": {"type": "array", "items": {"type": "string"}},
                "max_attachment_bytes": {"type": "integer"},
            },
            "required": ["raw_mime"],
        },
    },
    {
        "name": "audit_headers_and_lines",
        "description": "Check required RFC 5322 headers, MIME-Version, and line-length limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_mime": {"type": "string"},
            },
            "required": ["raw_mime"],
        },
    },
    {
        "name": "check_body_balance",
        "description": "Check text/plain vs text/html balance, empty parts, and active script tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_mime": {"type": "string"},
            },
            "required": ["raw_mime"],
        },
    },
    {
        "name": "audit_mime_message",
        "description": "Run full MIME audit (tree, attachments, headers, body balance) with score and verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_mime": {"type": "string"},
                "max_attachment_bytes": {"type": "integer"},
            },
            "required": ["raw_mime"],
        },
    },
]


def _parse_message(raw_mime: str) -> Message:
    if not isinstance(raw_mime, str) or not raw_mime.strip():
        raise ValueError("raw_mime must be a non-empty string")
    parser = email.parser.Parser()
    return parser.parsestr(raw_mime)


def _issue(severity: str, code: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def _part_size(part: Message) -> int:
    if part.is_multipart():
        return 0
    payload = part.get_payload(decode=True)
    if isinstance(payload, (bytes, bytearray)):
        return len(payload)
    raw = part.get_payload()
    return len(raw.encode("utf-8", errors="replace")) if isinstance(raw, str) else 0


def _build_node(part: Message, depth: int) -> dict[str, Any]:
    node: dict[str, Any] = {
        "content_type": part.get_content_type(),
        "charset": part.get_content_charset(),
        "disposition": part.get_content_disposition(),
        "filename": part.get_filename(),
        "encoding": part.get("Content-Transfer-Encoding"),
        "size_bytes": _part_size(part),
        "depth": depth,
        "children": [],
    }
    if part.is_multipart():
        for child in part.get_payload() or []:
            if isinstance(child, Message):
                node["children"].append(_build_node(child, depth + 1))
    return node


def parse_mime_tree(raw_mime: str) -> dict[str, Any]:
    """Parse raw MIME text into a nested multipart structure tree."""
    msg = _parse_message(raw_mime)
    tree = _build_node(msg, 0)
    total_parts = sum(1 for _ in msg.walk())
    return {
        "is_multipart": msg.is_multipart(),
        "root_content_type": msg.get_content_type(),
        "total_parts": total_parts,
        "tree": tree,
    }


def _file_extensions(filename: str) -> list[str]:
    lower = filename.strip().lower()
    if "." not in lower:
        return []
    segments = [s for s in lower.split(".") if s]
    if len(segments) < 2:
        return []
    return [f".{s}" for s in segments[1:]]


def audit_attachments(
    raw_mime: str,
    blocked_extensions: list[str] | None = None,
    max_attachment_bytes: int = 10485760,
) -> dict[str, Any]:
    """Audit attachments for risky extensions, double extensions, and MIME mismatches."""
    msg = _parse_message(raw_mime)
    blocked = (
        {e.strip().lower() if e.strip().startswith(".") else "." + e.strip().lower() for e in blocked_extensions}
        if blocked_extensions is not None
        else DEFAULT_RISKY_EXTS
    )
    attachments: list[dict[str, Any]] = []
    issues: list[dict[str, str]] = []

    for part in msg.walk():
        if part.is_multipart():
            continue
        disp = part.get_content_disposition()
        filename = part.get_filename()
        if disp != "attachment" and not filename:
            continue
        size = _part_size(part)
        ctype = part.get_content_type().lower()
        name = filename or "(unnamed)"
        exts = _file_extensions(name)
        final_ext = exts[-1] if exts else ""
        attachments.append({
            "filename": name,
            "content_type": ctype,
            "disposition": disp,
            "size_bytes": size,
            "extension": final_ext,
        })
        if final_ext in blocked:
            issues.append(_issue("critical", "RISKY_ATTACHMENT_EXT", f"Attachment '{name}' has blocked/risky extension '{final_ext}'"))
        if len(exts) >= 2 and exts[-1] in blocked and exts[-2] in _DECOY_EXTS:
            issues.append(_issue("critical", "DOUBLE_EXTENSION_SPOOF", f"Attachment '{name}' uses deceptive double extension '{exts[-2]}{exts[-1]}'"))
        if size > int(max_attachment_bytes):
            issues.append(_issue("high", "ATTACHMENT_TOO_LARGE", f"Attachment '{name}' size {size} exceeds limit {max_attachment_bytes}"))
        expected_mimes = _EXT_MIME_HINTS.get(final_ext)
        if expected_mimes and ctype not in expected_mimes and ctype != "application/octet-stream":
            issues.append(_issue("medium", "MIME_EXT_MISMATCH", f"Attachment '{name}' claims MIME '{ctype}' which mismatches '{final_ext}'"))

    return {
        "attachment_count": len(attachments),
        "attachments": attachments,
        "issues": issues,
    }


def audit_headers_and_lines(raw_mime: str) -> dict[str, Any]:
    """Validate required RFC 5322 headers, MIME-Version, and line-length bounds."""
    msg = _parse_message(raw_mime)
    issues: list[dict[str, str]] = []

    for header in ("From", "Date", "Message-ID"):
        if not msg.get(header):
            sev = "medium" if header == "From" else "low"
            issues.append(_issue(sev, f"MISSING_{header.upper().replace('-', '_')}", f"Header '{header}' is missing"))

    if msg.is_multipart() and not msg.get("MIME-Version"):
        issues.append(_issue("medium", "MISSING_MIME_VERSION", "Multipart message is missing 'MIME-Version: 1.0' header"))

    normalized = raw_mime.replace("\r\n", "\n").replace("\r", "\n")
    over_998 = 0
    over_78 = 0
    max_line_len = 0
    header_section = normalized.split("\n\n", 1)[0]
    for line in normalized.split("\n"):
        length = len(line.encode("utf-8", errors="replace"))
        max_line_len = max(max_line_len, length)
        if length > 998:
            over_998 += 1
        elif length > 78:
            over_78 += 1

    if over_998 > 0:
        issues.append(_issue("high", "LINE_OVER_998", f"Found {over_998} line(s) exceeding RFC 5322 998-byte hard limit"))
    elif over_78 > 0:
        issues.append(_issue("info", "LINE_OVER_78", f"Found {over_78} line(s) exceeding RFC 5322 78-byte recommendation"))

    non_ascii_headers = sum(1 for ch in header_section if ord(ch) > 127)
    if non_ascii_headers > 0:
        issues.append(_issue("medium", "UNENCODED_HEADER_CHARS", f"Header block contains {non_ascii_headers} raw non-ASCII character(s)"))

    return {
        "has_from": bool(msg.get("From")),
        "has_date": bool(msg.get("Date")),
        "has_message_id": bool(msg.get("Message-ID")),
        "has_mime_version": bool(msg.get("MIME-Version")),
        "max_line_bytes": max_line_len,
        "lines_over_998": over_998,
        "issues": issues,
    }


def check_body_balance(raw_mime: str) -> dict[str, Any]:
    """Check text/plain vs text/html balance, empty bodies, and active script tags."""
    msg = _parse_message(raw_mime)
    plain_bytes = 0
    html_bytes = 0
    html_text_chars = 0
    has_plain = False
    has_html = False
    has_script = False
    issues: list[dict[str, str]] = []

    for part in msg.walk():
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        ctype = part.get_content_type().lower()
        raw_bytes = part.get_payload(decode=True)
        if not isinstance(raw_bytes, (bytes, bytearray)):
            raw_str = part.get_payload()
            raw_bytes = raw_str.encode("utf-8", errors="replace") if isinstance(raw_str, str) else b""
        charset = part.get_content_charset() or "utf-8"
        text = raw_bytes.decode(charset, errors="replace")
        if ctype == "text/plain":
            has_plain = True
            plain_bytes += len(raw_bytes)
        elif ctype == "text/html":
            has_html = True
            html_bytes += len(raw_bytes)
            stripped = _HTML_TAG_RE.sub(" ", text)
            html_text_chars += len("".join(stripped.split()))
            if _SCRIPT_TAG in text.lower():
                has_script = True
                issues.append(_issue("high", "HTML_SCRIPT_TAG", "HTML body part contains an active script tag"))

    if has_html and not has_plain:
        issues.append(_issue("medium", "HTML_ONLY_BODY", "Message contains text/html without a text/plain fallback"))
    if not has_plain and not has_html:
        issues.append(_issue("medium", "EMPTY_BODY", "Message has neither text/plain nor text/html body parts"))
    if has_plain and plain_bytes == 0 and has_html:
        issues.append(_issue("low", "EMPTY_PLAIN_PART", "text/plain fallback part is empty"))

    ratio = round((html_text_chars / html_bytes), 3) if html_bytes > 0 else 0.0
    if has_html and html_bytes > 200 and ratio < 0.1:
        issues.append(_issue("low", "LOW_TEXT_TO_HTML_RATIO", f"Low text-to-HTML ratio ({ratio}); may trigger content filters"))

    return {
        "has_text_plain": has_plain,
        "has_text_html": has_html,
        "plain_bytes": plain_bytes,
        "html_bytes": html_bytes,
        "text_to_html_ratio": ratio,
        "has_script_tag": has_script,
        "issues": issues,
    }


def audit_mime_message(raw_mime: str, max_attachment_bytes: int = 10485760) -> dict[str, Any]:
    """Run complete MIME audit and compute safety score and verdict."""
    tree = parse_mime_tree(raw_mime)
    att = audit_attachments(raw_mime, max_attachment_bytes=max_attachment_bytes)
    hdr = audit_headers_and_lines(raw_mime)
    body = check_body_balance(raw_mime)

    all_issues = att["issues"] + hdr["issues"] + body["issues"]
    penalties = {"critical": 40, "high": 20, "medium": 10, "low": 4, "info": 0}
    score = max(0, 100 - sum(penalties.get(i["severity"], 0) for i in all_issues))
    sevs = {i["severity"] for i in all_issues}
    verdict = "block" if "critical" in sevs else ("warn" if ("high" in sevs or "medium" in sevs) else "pass")
    return {
        "verdict": verdict,
        "score": score,
        "issue_count": len(all_issues),
        "issues": all_issues,
        "tree_summary": {"is_multipart": tree["is_multipart"], "total_parts": tree["total_parts"]},
        "attachments": att,
        "headers": hdr,
        "body": body,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_mime_tree":
            res = parse_mime_tree(args["raw_mime"])
        elif tool_name == "audit_attachments":
            res = audit_attachments(
                args["raw_mime"],
                args.get("blocked_extensions"),
                int(args.get("max_attachment_bytes", 10485760)),
            )
        elif tool_name == "audit_headers_and_lines":
            res = audit_headers_and_lines(args["raw_mime"])
        elif tool_name == "check_body_balance":
            res = check_body_balance(args["raw_mime"])
        elif tool_name == "audit_mime_message":
            res = audit_mime_message(args["raw_mime"], int(args.get("max_attachment_bytes", 10485760)))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 2045/2046 MIME message auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
