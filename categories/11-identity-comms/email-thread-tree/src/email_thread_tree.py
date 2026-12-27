"""Pure-stdlib RFC 5322 email header parser, thread reconstructor, and spoofing-cue detector."""

from __future__ import annotations

import argparse
import email.parser
import email.utils
import json
import re
import sys
from datetime import timezone
from typing import Any

PLUGIN_ID = "superai-email-thread-tree"

_MSG_ID_RE = re.compile(r"<([^>\s]+)>")
_SUBJECT_PREFIX_RE = re.compile(r"^(?:\s*(?:re|fwd?|aw|sv|答复|回复|转发)\s*[:：]\s*)+", re.IGNORECASE)
_EMBEDDED_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}")
_AUTH_VERDICT_RE = re.compile(r"\b(spf|dkim|dmarc)\s*=\s*(pass|fail|softfail|neutral|none|permerror|temperror)\b", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_email_headers",
        "description": "Parse raw RFC 5322 email headers into structured threading and auth fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_headers": {"type": "string"},
            },
            "required": ["raw_headers"],
        },
    },
    {
        "name": "build_thread_tree",
        "description": "Reconstruct nested conversation reply trees from Message-ID, In-Reply-To, and References.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "detect_spoofing_cues",
        "description": "Detect Reply-To mismatch, Return-Path mismatch, display-name spoofing, and auth fails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_headers": {"type": "string"},
            },
            "required": ["raw_headers"],
        },
    },
    {
        "name": "summarize_thread_timeline",
        "description": "Summarize thread participants, elapsed duration, response gaps, and risk cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "render_thread_markdown",
        "description": "Render an indented Markdown conversation tree and summary metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array"},
                "title": {"type": "string"},
            },
            "required": ["messages"],
        },
    },
]


def _extract_ids(header_val: str | None) -> list[str]:
    if not header_val:
        return []
    found = _MSG_ID_RE.findall(header_val)
    if found:
        return [x.strip() for x in found if x.strip()]
    cleaned = header_val.strip().strip("<>")
    return [cleaned] if cleaned else []


def _domain_of(addr: str) -> str:
    return addr.rsplit("@", 1)[1].lower() if "@" in addr else ""


def _normalize_subject(subject: str) -> str:
    return _SUBJECT_PREFIX_RE.sub("", (subject or "").strip()).strip().lower()


def _parse_addr_obj(raw: str | None) -> dict[str, str]:
    if not raw:
        return {"name": "", "address": "", "domain": ""}
    name, addr = email.utils.parseaddr(raw)
    clean_addr = addr.strip().lower()
    return {"name": name.strip(), "address": clean_addr, "domain": _domain_of(clean_addr)}


def parse_email_headers(raw_headers: str) -> dict[str, Any]:
    """Parse raw RFC 5322 email header text into structured JSON."""
    if not isinstance(raw_headers, str) or not raw_headers.strip():
        raise ValueError("raw_headers must be a non-empty string")
    parser = email.parser.HeaderParser()
    msg = parser.parsestr(raw_headers.strip() + "\n\n", headersonly=True)

    msg_ids = _extract_ids(msg.get("Message-ID"))
    in_reply_to = _extract_ids(msg.get("In-Reply-To"))
    references = _extract_ids(msg.get("References"))

    from_obj = _parse_addr_obj(msg.get("From"))
    reply_to_obj = _parse_addr_obj(msg.get("Reply-To"))
    return_path_obj = _parse_addr_obj(msg.get("Return-Path"))

    to_list = [addr.strip().lower() for _, addr in email.utils.getaddresses(msg.get_all("To", [])) if addr.strip()]
    cc_list = [addr.strip().lower() for _, addr in email.utils.getaddresses(msg.get_all("Cc", [])) if addr.strip()]

    subject = str(msg.get("Subject", "")).strip()
    date_raw = str(msg.get("Date", "")).strip()
    date_iso: str | None = None
    epoch: float | None = None
    if date_raw:
        try:
            dt = email.utils.parsedate_to_datetime(date_raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt_utc = dt.astimezone(timezone.utc)
            date_iso = dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
            epoch = dt_utc.timestamp()
        except (TypeError, ValueError):
            date_iso = None

    auth_raw = " ; ".join(msg.get_all("Authentication-Results", []))
    auth_results: dict[str, str] = {}
    for match in _AUTH_VERDICT_RE.finditer(auth_raw):
        auth_results[match.group(1).lower()] = match.group(2).lower()

    return {
        "message_id": msg_ids[0] if msg_ids else None,
        "in_reply_to": in_reply_to[0] if in_reply_to else None,
        "references": references,
        "from": from_obj,
        "reply_to": reply_to_obj if reply_to_obj["address"] else None,
        "return_path": return_path_obj if return_path_obj["address"] else None,
        "to": to_list,
        "cc": cc_list,
        "subject": subject,
        "normalized_subject": _normalize_subject(subject),
        "date_raw": date_raw or None,
        "date_iso": date_iso,
        "timestamp": epoch,
        "auth_results": auth_results,
    }


def _coerce_message(item: Any, idx: int) -> dict[str, Any]:
    if isinstance(item, str):
        parsed = parse_email_headers(item)
    elif isinstance(item, dict):
        if "raw_headers" in item and isinstance(item["raw_headers"], str):
            parsed = parse_email_headers(item["raw_headers"])
        else:
            parsed = {
                "message_id": (item.get("message_id") or f"synthetic-{idx}").strip("<>"),
                "in_reply_to": item.get("in_reply_to").strip("<>") if isinstance(item.get("in_reply_to"), str) else None,
                "references": [str(r).strip("<>") for r in item.get("references", []) or []],
                "from": item["from"] if isinstance(item.get("from"), dict) else _parse_addr_obj(str(item.get("from", ""))),
                "reply_to": item["reply_to"] if isinstance(item.get("reply_to"), dict) else (
                    _parse_addr_obj(str(item["reply_to"])) if item.get("reply_to") else None
                ),
                "return_path": item["return_path"] if isinstance(item.get("return_path"), dict) else (
                    _parse_addr_obj(str(item["return_path"])) if item.get("return_path") else None
                ),
                "to": list(item.get("to", [])),
                "cc": list(item.get("cc", [])),
                "subject": str(item.get("subject", "")),
                "normalized_subject": _normalize_subject(str(item.get("subject", ""))),
                "date_raw": item.get("date_raw"),
                "date_iso": item.get("date_iso"),
                "timestamp": item.get("timestamp"),
                "auth_results": dict(item.get("auth_results", {})),
            }
    else:
        raise ValueError(f"Message at index {idx} must be a header string or object")
    if not parsed.get("message_id"):
        parsed["message_id"] = f"synthetic-{idx}"
    return parsed


def _compute_spoof_cues_from_parsed(parsed: dict[str, Any]) -> list[dict[str, str]]:
    cues: list[dict[str, str]] = []
    from_info = parsed.get("from") or {}
    from_addr = str(from_info.get("address", "")).lower()
    from_domain = str(from_info.get("domain", "")).lower()
    from_name = str(from_info.get("name", ""))

    if not parsed.get("message_id"):
        cues.append({"severity": "low", "code": "MISSING_MESSAGE_ID", "message": "Message lacks Message-ID header"})

    reply_to = parsed.get("reply_to")
    if isinstance(reply_to, dict) and reply_to.get("address"):
        rt_dom = str(reply_to.get("domain", "")).lower()
        if from_domain and rt_dom and rt_dom != from_domain:
            cues.append({
                "severity": "high",
                "code": "REPLY_TO_DOMAIN_MISMATCH",
                "message": f"Reply-To domain '{rt_dom}' differs from From domain '{from_domain}'",
            })

    ret_path = parsed.get("return_path")
    if isinstance(ret_path, dict) and ret_path.get("address"):
        rp_dom = str(ret_path.get("domain", "")).lower()
        if from_domain and rp_dom and rp_dom != from_domain and not rp_dom.endswith("." + from_domain):
            cues.append({
                "severity": "medium",
                "code": "RETURN_PATH_MISMATCH",
                "message": f"Return-Path domain '{rp_dom}' differs from From domain '{from_domain}'",
            })

    for embedded in _EMBEDDED_EMAIL_RE.findall(from_name):
        if embedded.lower() != from_addr:
            cues.append({
                "severity": "high",
                "code": "DISPLAY_NAME_EMAIL_SPOOF",
                "message": f"Display name contains '{embedded}' which differs from From address '{from_addr}'",
            })

    auth = parsed.get("auth_results") or {}
    for proto in ("spf", "dkim", "dmarc"):
        verdict = str(auth.get(proto, "")).lower()
        if verdict in ("fail", "permerror", "softfail"):
            sev = "high" if proto == "dmarc" or verdict == "fail" else "medium"
            cues.append({
                "severity": sev,
                "code": f"{proto.upper()}_AUTH_FAILURE",
                "message": f"Authentication-Results reported {proto}={verdict}",
            })
    return cues


def detect_spoofing_cues(raw_headers: str) -> dict[str, Any]:
    """Analyze raw RFC 5322 headers for reply-to, return-path, and auth spoofing cues."""
    parsed = parse_email_headers(raw_headers)
    cues = _compute_spoof_cues_from_parsed(parsed)
    sevs = {c["severity"] for c in cues}
    if "high" in sevs:
        risk = "high"
    elif "medium" in sevs:
        risk = "medium"
    elif "low" in sevs:
        risk = "low"
    else:
        risk = "none"
    return {
        "message_id": parsed["message_id"],
        "from": parsed["from"],
        "risk_level": risk,
        "cue_count": len(cues),
        "cues": cues,
    }


def build_thread_tree(messages: list[Any]) -> dict[str, Any]:
    """Reconstruct nested reply trees from Message-ID, In-Reply-To, and References."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    parsed_list = [_coerce_message(m, i) for i, m in enumerate(messages)]
    by_id: dict[str, dict[str, Any]] = {}
    for msg in parsed_list:
        by_id[msg["message_id"]] = msg

    children: dict[str, list[str]] = {mid: [] for mid in by_id}
    roots: list[str] = []
    orphan_replies: list[str] = []

    for msg in parsed_list:
        mid = msg["message_id"]
        parent_id: str | None = None
        if msg.get("in_reply_to") and msg["in_reply_to"] in by_id and msg["in_reply_to"] != mid:
            parent_id = msg["in_reply_to"]
        else:
            for ref in reversed(msg.get("references", [])):
                if ref in by_id and ref != mid:
                    parent_id = ref
                    break
        if parent_id is not None:
            children[parent_id].append(mid)
        else:
            roots.append(mid)
            if msg.get("in_reply_to") or msg.get("references"):
                orphan_replies.append(mid)

    def _build_node(mid: str, depth: int, seen: set[str]) -> dict[str, Any]:
        msg = by_id[mid]
        if mid in seen:
            return {"message_id": mid, "subject": msg["subject"], "from": msg["from"]["address"], "date_iso": msg["date_iso"], "depth": depth, "children": []}
        next_seen = seen | {mid}
        kid_ids = sorted(children.get(mid, []), key=lambda k: by_id[k].get("timestamp") or 0.0)
        return {
            "message_id": mid,
            "subject": msg["subject"],
            "from": msg["from"]["address"],
            "date_iso": msg["date_iso"],
            "depth": depth,
            "children": [_build_node(kid, depth + 1, next_seen) for kid in kid_ids],
        }

    roots.sort(key=lambda k: by_id[k].get("timestamp") or 0.0)
    trees = [_build_node(r, 0, set()) for r in roots]

    def _max_depth(node: dict[str, Any]) -> int:
        if not node["children"]:
            return node["depth"]
        return max(_max_depth(c) for c in node["children"])

    max_depth = max((_max_depth(t) for t in trees), default=0)
    return {
        "message_count": len(parsed_list),
        "root_count": len(trees),
        "max_depth": max_depth,
        "orphan_replies": orphan_replies,
        "trees": trees,
    }


def summarize_thread_timeline(messages: list[Any]) -> dict[str, Any]:
    """Summarize chronological thread timeline, participants, gaps, and spoofing cues."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    parsed_list = [_coerce_message(m, i) for i, m in enumerate(messages)]
    ordered = sorted(parsed_list, key=lambda m: (m["timestamp"] is None, m["timestamp"] or 0.0))

    participants: set[str] = set()
    subjects: set[str] = set()
    spoof_flagged: list[dict[str, Any]] = []
    timeline: list[dict[str, Any]] = []
    prev_ts: float | None = None
    gaps: list[float] = []

    for msg in ordered:
        sender = msg["from"]["address"]
        if sender:
            participants.add(sender)
        for rcpt in msg["to"] + msg["cc"]:
            participants.add(rcpt)
        if msg["normalized_subject"]:
            subjects.add(msg["normalized_subject"])
        cues = _compute_spoof_cues_from_parsed(msg)
        if cues:
            spoof_flagged.append({"message_id": msg["message_id"], "cues": cues})
        gap_min: float | None = None
        if msg["timestamp"] is not None and prev_ts is not None:
            gap_min = round((msg["timestamp"] - prev_ts) / 60.0, 2)
            gaps.append(gap_min)
        if msg["timestamp"] is not None:
            prev_ts = msg["timestamp"]
        timeline.append({
            "message_id": msg["message_id"],
            "date_iso": msg["date_iso"],
            "from": sender,
            "subject": msg["subject"],
            "gap_minutes": gap_min,
            "cue_count": len(cues),
        })

    ts_values = [m["timestamp"] for m in ordered if m["timestamp"] is not None]
    duration_min = round((max(ts_values) - min(ts_values)) / 60.0, 2) if len(ts_values) >= 2 else 0.0

    return {
        "message_count": len(ordered),
        "participant_count": len(participants),
        "participants": sorted(participants),
        "subject_count": len(subjects),
        "duration_minutes": duration_min,
        "max_gap_minutes": max(gaps) if gaps else 0.0,
        "spoof_flagged_count": len(spoof_flagged),
        "spoof_flagged": spoof_flagged,
        "timeline": timeline,
    }


def render_thread_markdown(messages: list[Any], title: str = "Email Thread") -> dict[str, Any]:
    """Render an indented Markdown conversation tree with summary metrics."""
    tree = build_thread_tree(messages)
    summary = summarize_thread_timeline(messages)
    lines = [
        f"# {title}",
        "",
        f"- Messages: {tree['message_count']} | Roots: {tree['root_count']} | Max Depth: {tree['max_depth']}",
        f"- Participants: {summary['participant_count']} | Duration: {summary['duration_minutes']} min | Spoof Alerts: {summary['spoof_flagged_count']}",
        "",
    ]

    def _emit(node: dict[str, Any]) -> None:
        indent = "  " * node["depth"]
        stamp = node["date_iso"] or "no-date"
        lines.append(f"{indent}- `{stamp}` **{node['from'] or 'unknown'}** — {node['subject']} (`{node['message_id']}`)")
        for kid in node["children"]:
            _emit(kid)

    for root in tree["trees"]:
        _emit(root)

    return {"format": "markdown", "message_count": tree["message_count"], "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_email_headers":
            res = parse_email_headers(args["raw_headers"])
        elif tool_name == "build_thread_tree":
            res = build_thread_tree(args["messages"])
        elif tool_name == "detect_spoofing_cues":
            res = detect_spoofing_cues(args["raw_headers"])
        elif tool_name == "summarize_thread_timeline":
            res = summarize_thread_timeline(args["messages"])
        elif tool_name == "render_thread_markdown":
            res = render_thread_markdown(args["messages"], str(args.get("title", "Email Thread")))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 5322 email header and thread tree tool")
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
