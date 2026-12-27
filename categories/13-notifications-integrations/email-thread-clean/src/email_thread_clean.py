"""Email Quote-Stripper & Thread Normalizer (superai-email-thread-clean).

Pure Python 3.12 standard-library module removing nested reply quotes, mobile
signatures, and confidentiality footers, normalizing Re/Fwd subjects, and
reconstructing clean chronological threads.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-email-thread-clean"

REPLY_HEADER_PATTERNS = (
    r"^\s*On .+wrote\s*[:：]\s*$",
    r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$",
    r"^\s*-{2,}\s*Forwarded message\s*-{2,}\s*$",
    r"^\s*-{2,}\s*原始邮件\s*-{2,}\s*$",
    r"^\s*在\s+.+写道\s*[:：]\s*$",
)

MOBILE_SIG_PATTERNS = (
    r"^\s*Sent from my (?:iPhone|iPad|Android|phone|mobile|device).*$",
    r"^\s*Get Outlook for .*$",
    r"^\s*发自我的(?:手机|设备|客户端).*$",
    r"^\s*--\s*$",
)

LEGAL_KEYWORDS = (
    "confidential",
    "intended recipient",
    "privileged",
    "unauthorized disclosure",
    "please notify the sender",
    "if you received this email in error",
    "unsubscribe",
    "保密信息",
    "如您误收",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "strip_email_quotes",
        "description": "Strip nested '>' reply quotes, reply header markers, and mobile signatures from raw email text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "remove_signatures": {"type": "boolean", "default": True},
            },
            "required": ["body"],
        },
    },
    {
        "name": "strip_legal_footers",
        "description": "Detect and remove trailing legal confidentiality disclaimers and unsubscribe boilerplate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
            },
            "required": ["body"],
        },
    },
    {
        "name": "normalize_email_thread",
        "description": "Clean, deduplicate, and chronologically organize raw multi-message email records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "strip_footers": {"type": "boolean", "default": True},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "summarize_thread_compression",
        "description": "Compute byte, character, line, and estimated token reduction achieved by cleaning an email thread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["messages"],
        },
    },
]


def _is_reply_header(line: str) -> bool:
    return any(re.match(pat, line, flags=re.IGNORECASE) for pat in REPLY_HEADER_PATTERNS)


def _is_sig_marker(line: str) -> bool:
    return any(re.match(pat, line, flags=re.IGNORECASE) for pat in MOBILE_SIG_PATTERNS)


def _normalize_subject(subject: str) -> str:
    text = str(subject or "").strip()
    while True:
        updated = re.sub(r"^(?:re|fwd|fw|回复|转发)\s*[:：]\s*", "", text, flags=re.IGNORECASE).strip()
        if updated == text:
            break
        text = updated
    return text or "(no subject)"


def _parse_iso_utc(raw: str) -> datetime:
    text = str(raw or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def strip_email_quotes(
    body: str,
    remove_signatures: bool = True,
) -> dict[str, Any]:
    """Remove nested '>' quote layers, reply headers, and mobile signatures."""
    if not isinstance(body, str):
        raise ValueError("body must be a string")

    kept_lines: list[str] = []
    removed_quote_lines = 0
    removed_sig_lines = 0
    hit_quote_header = False

    for line in body.splitlines():
        stripped = line.strip()
        if _is_reply_header(line):
            hit_quote_header = True
            removed_quote_lines += 1
            continue
        if hit_quote_header or stripped.startswith(">"):
            removed_quote_lines += 1
            continue
        if remove_signatures and _is_sig_marker(line):
            removed_sig_lines += 1
            break
        kept_lines.append(line.rstrip())

    while kept_lines and not kept_lines[-1].strip():
        kept_lines.pop()
    while kept_lines and not kept_lines[0].strip():
        kept_lines.pop(0)

    cleaned = "\n".join(kept_lines)
    return {
        "cleaned_body": cleaned,
        "original_chars": len(body),
        "cleaned_chars": len(cleaned),
        "removed_quote_lines": removed_quote_lines,
        "removed_sig_lines": removed_sig_lines,
    }


def strip_legal_footers(body: str) -> dict[str, Any]:
    """Remove trailing legal disclaimer and unsubscribe boilerplate paragraphs."""
    if not isinstance(body, str):
        raise ValueError("body must be a string")

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
    removed: list[str] = []
    while paragraphs:
        tail_low = paragraphs[-1].lower()
        hits = sum(1 for kw in LEGAL_KEYWORDS if kw in tail_low)
        if hits >= 2 or (hits >= 1 and ("unsubscribe" in tail_low or "confidential" in tail_low or "保密信息" in tail_low)):
            removed.insert(0, paragraphs.pop())
        else:
            break

    cleaned = "\n\n".join(paragraphs)
    return {
        "cleaned_body": cleaned,
        "removed_footer_blocks": len(removed),
        "removed_chars": len(body) - len(cleaned),
    }


def normalize_email_thread(
    messages: list[dict[str, Any]],
    strip_footers: bool = True,
) -> dict[str, Any]:
    """Clean, deduplicate, and chronologically sort a multi-message thread."""
    if not isinstance(messages, list):
        raise ValueError("messages must be a list")

    parsed: list[tuple[datetime, dict[str, Any]]] = []
    seen_hashes: set[str] = set()
    duplicates_removed = 0
    participants: list[str] = []
    canonical_subject = "(no subject)"

    for idx, raw in enumerate(messages):
        if not isinstance(raw, dict):
            raise ValueError(f"messages[{idx}] must be an object")
        sender = str(raw.get("sender", raw.get("from", "unknown@example.test"))).strip() or "unknown@example.test"
        dt = _parse_iso_utc(raw.get("timestamp", "2026-06-29T00:00:00Z"))
        subject = _normalize_subject(raw.get("subject", ""))
        if canonical_subject == "(no subject)" and subject != "(no subject)":
            canonical_subject = subject

        raw_body = str(raw.get("body", ""))
        q_res = strip_email_quotes(raw_body)
        body = q_res["cleaned_body"]
        if strip_footers:
            body = strip_legal_footers(body)["cleaned_body"]

        dedup_hash = hashlib.sha256(f"{sender.lower()}|{dt.strftime('%Y-%m-%dT%H:%M:%SZ')}|{body}".encode("utf-8")).hexdigest()
        if dedup_hash in seen_hashes:
            duplicates_removed += 1
            continue
        seen_hashes.add(dedup_hash)
        if sender not in participants:
            participants.append(sender)

        parsed.append(
            (
                dt,
                {
                    "id": str(raw.get("id", f"msg-{idx + 1}")).strip(),
                    "sender": sender,
                    "timestamp": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "subject": subject,
                    "body": body,
                },
            )
        )

    parsed.sort(key=lambda pair: (pair[0], pair[1]["id"]))
    ordered = [pair[1] for pair in parsed]
    return {
        "canonical_subject": canonical_subject,
        "participant_count": len(participants),
        "participants": participants,
        "input_message_count": len(messages),
        "normalized_message_count": len(ordered),
        "duplicates_removed": duplicates_removed,
        "messages": ordered,
    }


def summarize_thread_compression(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Measure character, line, and estimated token reduction from cleaning."""
    if not isinstance(messages, list):
        raise ValueError("messages must be a list")
    raw_text = "\n".join(str(m.get("body", "")) for m in messages if isinstance(m, dict))
    norm = normalize_email_thread(messages, strip_footers=True)
    clean_text = "\n".join(m["body"] for m in norm["messages"])

    raw_chars = len(raw_text)
    clean_chars = len(clean_text)
    saved_chars = max(0, raw_chars - clean_chars)
    pct = round((saved_chars / raw_chars * 100.0) if raw_chars else 0.0, 2)
    return {
        "raw_chars": raw_chars,
        "cleaned_chars": clean_chars,
        "saved_chars": saved_chars,
        "compression_pct": pct,
        "estimated_raw_tokens": raw_chars // 4,
        "estimated_cleaned_tokens": clean_chars // 4,
        "duplicates_removed": norm["duplicates_removed"],
    }


TOOL_HANDLERS = {
    "strip_email_quotes": strip_email_quotes,
    "strip_legal_footers": strip_legal_footers,
    "normalize_email_thread": normalize_email_thread,
    "summarize_thread_compression": summarize_thread_compression,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Email Quote-Stripper & Thread Normalizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
