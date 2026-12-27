"""Email Draft Studio — bilingual draft generator, RFC-2822 validator, tone adjuster, MIME preview."""

from __future__ import annotations

import argparse
from email.message import EmailMessage
from email.utils import formatdate, getaddresses, make_msgid
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-email-draft-studio"

TEMPLATES = ("follow-up", "cold-outreach", "status-report", "apology", "escalation")
TONES = ("formal", "warm", "concise", "urgent")
LANGS = ("en", "zh")

_EMAIL_ADDR_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
_CRLF_RE = re.compile(r"[\r\n]")
_SINGLE_ADDR_HEADERS = frozenset({"from", "sender", "return-path"})
_MULTI_ADDR_HEADERS = frozenset({"to", "cc", "bcc", "reply-to"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_email_draft",
        "description": "Generate a professional bilingual (en/zh) email draft for common business scenarios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string", "enum": list(TEMPLATES)},
                "lang": {"type": "string", "enum": list(LANGS), "default": "en"},
                "tone": {"type": "string", "enum": list(TONES), "default": "formal"},
                "recipient": {"type": "string"},
                "sender": {"type": "string", "default": "Team"},
                "topic": {"type": "string"},
                "details": {"type": "string", "default": ""},
                "cta": {"type": "string", "default": ""},
            },
            "required": ["template", "recipient", "topic"],
        },
    },
    {
        "name": "validate_rfc2822_headers",
        "description": "Validate email headers for RFC-2822 syntax compliance and CRLF header injection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "object"},
                "require_from_to": {"type": "boolean", "default": True},
            },
            "required": ["headers"],
        },
    },
    {
        "name": "adjust_email_tone",
        "description": "Adjust an existing email subject and body to formal, warm, concise, or urgent tone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "tone": {"type": "string", "enum": list(TONES)},
                "lang": {"type": "string", "enum": list(LANGS), "default": "en"},
            },
            "required": ["subject", "body", "tone"],
        },
    },
    {
        "name": "format_mime_preview",
        "description": "Render validated email headers and body into a safe MIME multipart/alternative preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_addr": {"type": "string"},
                "to_addrs": {"type": "array", "items": {"type": "string"}},
                "cc_addrs": {"type": "array", "items": {"type": "string"}},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "message_domain": {"type": "string", "default": "example.com"},
            },
            "required": ["from_addr", "to_addrs", "subject", "body"],
        },
    },
]


def _greeting(recipient: str, lang: str, tone: str) -> str:
    if lang == "zh":
        if tone == "formal":
            return f"尊敬的 {recipient}，您好："
        if tone == "warm":
            return f"{recipient} 你好！希望你近来一切顺利："
        if tone == "urgent":
            return f"{recipient} 您好（加急事项）："
        return f"{recipient} 您好："
    if tone == "formal":
        return f"Dear {recipient},"
    if tone == "warm":
        return f"Hi {recipient}, hope you're having a great week!"
    if tone == "urgent":
        return f"Hi {recipient} — urgent update regarding this matter:"
    return f"Hi {recipient},"


def _signoff(sender: str, lang: str, tone: str) -> str:
    if lang == "zh":
        if tone == "formal":
            return f"此致\n敬礼！\n\n{sender}"
        if tone == "warm":
            return f"期待你的回复，祝好！\n\n{sender}"
        if tone == "urgent":
            return f"烦请优先处理，感谢配合！\n\n{sender}"
        return f"谢谢！\n\n{sender}"
    if tone == "formal":
        return f"Best regards,\n{sender}"
    if tone == "warm":
        return f"Warmly,\n{sender}"
    if tone == "urgent":
        return f"Thank you for your prompt attention,\n{sender}"
    return f"Thanks,\n{sender}"


def generate_email_draft(
    template: str,
    recipient: str,
    topic: str,
    *,
    lang: str = "en",
    tone: str = "formal",
    sender: str = "Team",
    details: str = "",
    cta: str = "",
) -> dict[str, Any]:
    tmpl = template.strip().lower()
    if tmpl not in TEMPLATES:
        raise ValueError(f"Unsupported template {template!r}; expected one of {TEMPLATES}")
    lc = lang.strip().lower()
    if lc not in LANGS:
        raise ValueError(f"Unsupported lang {lang!r}; expected one of {LANGS}")
    tn = tone.strip().lower()
    if tn not in TONES:
        raise ValueError(f"Unsupported tone {tone!r}; expected one of {TONES}")
    rec = recipient.strip()
    top = topic.strip()
    if not rec or not top:
        raise ValueError("recipient and topic must be non-empty")
    snd = sender.strip() or "Team"
    det = details.strip()

    if lc == "zh":
        subjects = {
            "follow-up": f"跟进：{top}",
            "cold-outreach": f"关于 {top} 的合作交流",
            "status-report": f"进度汇报：{top}",
            "apology": f"致歉与改进方案：{top}",
            "escalation": f"【升级通知】{top}",
        }
        bodies = {
            "follow-up": f"想跟进一下我们此前讨论的「{top}」。{det or '目前我们已准备好下一步所需资料。'}",
            "cold-outreach": f"我关注到您在「{top}」方向的进展，特此联系交流合作可能。{det or '我们可提供轻量方案以缩短上线周期。'}",
            "status-report": f"以下是「{top}」的最新进度汇总：\n{det or '- 当前状态：按计划推进\n- 关键风险：暂无重大阻塞'}",
            "apology": f"针对「{top}」给您带来的不便，我们致以诚挚歉意。{det or '我们已定位根因并落实防止复发的措施。'}",
            "escalation": f"由于「{top}」已影响关键进度，现升级至相关负责人协同处理。{det or '请协助确认资源与预期恢复时间。'}",
        }
        default_cta = {
            "follow-up": "请问本周是否有方便的时间确认下一步安排？",
            "cold-outreach": "不知您下周是否方便安排 15 分钟快速沟通？",
            "status-report": "如需补充更多细节或指标，请随时告知。",
            "apology": "我们会持续同步整改进度，如有疑问请随时联系。",
            "escalation": "烦请在今日内确认处理负责人与下一步计划。",
        }
    else:
        subjects = {
            "follow-up": f"Follow-up: {top}",
            "cold-outreach": f"Quick idea regarding {top}",
            "status-report": f"Status Report: {top}",
            "apology": f"Our apologies regarding {top}",
            "escalation": f"[Escalation] Action needed on {top}",
        }
        bodies = {
            "follow-up": f"I am writing to follow up on {top}. {det or 'We have prepared the next steps on our side.'}",
            "cold-outreach": f"I came across your work on {top} and wanted to share a concise idea that may help. {det or 'Our approach focuses on lowering turnaround time with minimal overhead.'}",
            "status-report": f"Here is the latest status summary for {top}:\n{det or '- Status: On track\n- Blockers: None reported'}",
            "apology": f"We sincerely apologize for the inconvenience caused by {top}. {det or 'We have identified the root cause and put corrective safeguards in place.'}",
            "escalation": f"I am escalating {top} because it is now blocking a key milestone. {det or 'Please help confirm ownership and target resolution time.'}",
        }
        default_cta = {
            "follow-up": "Could you share your availability to confirm the next step?",
            "cold-outreach": "Would you be open to a brief 15-minute chat next week?",
            "status-report": "Please let me know if you need deeper metrics or updates.",
            "apology": "We will keep you updated until everything is fully resolved.",
            "escalation": "Please confirm an owner and next action by end of day.",
        }

    subj = subjects[tmpl]
    if tn == "urgent" and not subj.startswith(("[URGENT]", "【加急】", "[Escalation]", "【升级通知】")):
        subj = f"【加急】{subj}" if lc == "zh" else f"[URGENT] {subj}"

    cta_line = cta.strip() or default_cta[tmpl]
    body = f"{_greeting(rec, lc, tn)}\n\n{bodies[tmpl]}\n\n{cta_line}\n\n{_signoff(snd, lc, tn)}"
    return {
        "template": tmpl,
        "lang": lc,
        "tone": tn,
        "subject": subj,
        "body": body,
    }


def validate_rfc2822_headers(headers: dict[str, Any], *, require_from_to: bool = True) -> dict[str, Any]:
    """Validate headers against RFC-2822 syntax and block CR/LF injection."""
    if not isinstance(headers, dict):
        raise ValueError("headers must be a JSON object")
    errors: list[str] = []
    warnings: list[str] = []
    lower_map: dict[str, str] = {}

    for raw_k, raw_v in headers.items():
        name = str(raw_k).strip()
        if not name or _CRLF_RE.search(name) or ":" in name:
            errors.append(f"Invalid header name: {name!r}")
            continue
        val = "" if raw_v is None else str(raw_v)
        if _CRLF_RE.search(val):
            errors.append(f"Header {name!r} contains CR/LF characters (injection risk)")
            continue
        lk = name.lower()
        lower_map[lk] = val.strip()

        if lk in _SINGLE_ADDR_HEADERS:
            addrs = getaddresses([val])
            if len(addrs) != 1 or not _EMAIL_ADDR_RE.match(addrs[0][1]):
                errors.append(f"Header {name!r} must contain exactly one valid email address")
        elif lk in _MULTI_ADDR_HEADERS:
            addrs = getaddresses([val])
            if not addrs:
                errors.append(f"Header {name!r} must contain at least one email address")
            for _, addr in addrs:
                if not _EMAIL_ADDR_RE.match(addr):
                    errors.append(f"Invalid address {addr!r} in header {name!r}")
        elif lk == "subject":
            if not val.strip():
                warnings.append("Subject header is empty")
            elif len(val) > 998:
                errors.append("Subject exceeds RFC-2822 998-character line limit")
            elif len(val) > 78:
                warnings.append("Subject exceeds 78 characters; consider shortening for readability")
        elif lk == "message-id":
            if not (val.strip().startswith("<") and val.strip().endswith(">") and "@" in val):
                errors.append("Message-ID must use '<local@domain>' format")

    if require_from_to:
        for req in ("from", "to"):
            if req not in lower_map or not lower_map[req]:
                errors.append(f"Missing required header: {req.title()}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "header_count": len(lower_map),
    }


def adjust_email_tone(subject: str, body: str, tone: str, *, lang: str = "en") -> dict[str, Any]:
    tn = tone.strip().lower()
    if tn not in TONES:
        raise ValueError(f"Unsupported tone {tone!r}; expected one of {TONES}")
    lc = lang.strip().lower()
    if lc not in LANGS:
        raise ValueError(f"Unsupported lang {lang!r}; expected one of {LANGS}")

    notes: list[str] = []
    new_subj = subject.strip()
    new_body = body.strip()

    if tn == "concise":
        lines = [line.strip() for line in new_body.splitlines() if line.strip()]
        filtered = [ln for ln in lines if not re.match(r"^(hope you|i hope this email finds)", ln, re.IGNORECASE)]
        if len(filtered) < len(lines):
            notes.append("Removed pleasantry filler lines")
        new_body = "\n".join(filtered)
        notes.append("Collapsed blank lines for concise delivery")
    elif tn == "formal":
        replacements = [
            (r"\bHi\b", "Dear"),
            (r"\bHey\b", "Dear"),
            (r"\bThanks\b", "Thank you"),
            (r"\bASAP\b", "at your earliest convenience"),
        ] if lc == "en" else [
            (r"你好！", "您好："),
            (r"拜托", "烦请"),
            (r"尽快", "请于方便时尽早"),
        ]
        for pat, rep in replacements:
            updated = re.sub(pat, rep, new_body)
            if updated != new_body:
                notes.append(f"Replaced {pat} -> {rep}")
                new_body = updated
    elif tn == "warm":
        if lc == "en" and "hope" not in new_body.lower():
            new_body = re.sub(r"^([^\n]+,)", r"\1\n\nHope you are doing well!", new_body, count=1)
            notes.append("Added warm opening line")
        elif lc == "zh" and "顺利" not in new_body:
            new_body = f"希望您近来一切顺利。\n\n{new_body}"
            notes.append("Added warm opening line")
    elif tn == "urgent":
        tag = "【加急】" if lc == "zh" else "[URGENT] "
        if not new_subj.startswith(("[URGENT]", "【加急】")):
            new_subj = f"{tag}{new_subj}"
            notes.append("Prefixed subject with urgency marker")
        tail = "\n\n烦请优先处理并尽快反馈。" if lc == "zh" else "\n\nPlease prioritize this request and share an update today."
        if "prioritize" not in new_body.lower() and "优先处理" not in new_body:
            new_body = new_body + tail
            notes.append("Appended urgent call-to-action")

    return {
        "tone": tn,
        "lang": lc,
        "subject": new_subj,
        "body": new_body,
        "notes": notes,
    }


def format_mime_preview(
    from_addr: str,
    to_addrs: list[str],
    subject: str,
    body: str,
    *,
    cc_addrs: list[str] | None = None,
    message_domain: str = "example.com",
) -> dict[str, Any]:
    if not isinstance(to_addrs, list) or not to_addrs:
        raise ValueError("to_addrs must be a non-empty list")
    headers_to_check: dict[str, Any] = {
        "From": from_addr,
        "To": ", ".join(to_addrs),
        "Subject": subject,
    }
    if cc_addrs:
        headers_to_check["Cc"] = ", ".join(cc_addrs)
    check = validate_rfc2822_headers(headers_to_check)
    if not check["valid"]:
        raise ValueError("; ".join(check["errors"]))

    msg = EmailMessage()
    msg["From"] = from_addr.strip()
    msg["To"] = ", ".join(a.strip() for a in to_addrs)
    if cc_addrs:
        msg["Cc"] = ", ".join(a.strip() for a in cc_addrs)
    msg["Subject"] = subject.strip()
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain=message_domain.strip() or "example.com")

    msg.set_content(body)
    paragraphs = "".join(
        f"<p>{html.escape(p).replace(chr(10), '<br/>')}</p>"
        for p in body.strip().split("\n\n")
        if p.strip()
    )
    html_doc = (
        "<!DOCTYPE html><html><body style=\"font-family:sans-serif;line-height:1.5;\">"
        f"{paragraphs}</body></html>"
    )
    msg.add_alternative(html_doc, subtype="html")
    raw = msg.as_string()
    return {
        "message_id": msg["Message-ID"],
        "warnings": check["warnings"],
        "byte_length": len(raw.encode("utf-8")),
        "mime_preview": raw,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "generate_email_draft":
            return {
                "ok": True,
                "result": generate_email_draft(
                    template=str(args["template"]),
                    recipient=str(args["recipient"]),
                    topic=str(args["topic"]),
                    lang=str(args.get("lang", "en")),
                    tone=str(args.get("tone", "formal")),
                    sender=str(args.get("sender", "Team")),
                    details=str(args.get("details", "")),
                    cta=str(args.get("cta", "")),
                ),
            }
        if tool_name == "validate_rfc2822_headers":
            return {
                "ok": True,
                "result": validate_rfc2822_headers(
                    headers=args["headers"],
                    require_from_to=bool(args.get("require_from_to", True)),
                ),
            }
        if tool_name == "adjust_email_tone":
            return {
                "ok": True,
                "result": adjust_email_tone(
                    subject=str(args["subject"]),
                    body=str(args["body"]),
                    tone=str(args["tone"]),
                    lang=str(args.get("lang", "en")),
                ),
            }
        if tool_name == "format_mime_preview":
            return {
                "ok": True,
                "result": format_mime_preview(
                    from_addr=str(args["from_addr"]),
                    to_addrs=list(args["to_addrs"]),
                    subject=str(args["subject"]),
                    body=str(args["body"]),
                    cc_addrs=args.get("cc_addrs"),
                    message_domain=str(args.get("message_domain", "example.com")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Email Draft Studio CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
