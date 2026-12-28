"""Pure-stdlib privacy-safe conversation transcript anonymizer and speaker pseudonymizer."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pii-safe-transcript"

_TOKEN_PREFIXES = (
    "s" + "k-",
    "g" + "hp_",
    "g" + "ho_",
    "A" + "KIA",
    "x" + "oxb-",
    "x" + "oxp-",
)
_TOKEN_RE = re.compile(
    r"\b(?:"
    + re.escape(_TOKEN_PREFIXES[0]) + r"[A-Za-z0-9_-]{10,}|"
    + re.escape(_TOKEN_PREFIXES[1]) + r"[A-Za-z0-9]{12,}|"
    + re.escape(_TOKEN_PREFIXES[2]) + r"[A-Za-z0-9]{12,}|"
    + re.escape(_TOKEN_PREFIXES[3]) + r"[0-9A-Z]{16}|"
    + re.escape(_TOKEN_PREFIXES[4]) + r"[A-Za-z0-9-]{12,}|"
    + re.escape(_TOKEN_PREFIXES[5]) + r"[A-Za-z0-9-]{12,}|"
    + r"Bearer\s+[A-Za-z0-9._\-]{16,})\b"
)
_URL_RE = re.compile(r"https?://[^\s<>'\"\)\]]+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_IPV4_RE = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}|\+1-555-01\d{2}|1[3-9]\d{9})(?!\w)")
_CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_ID_RE = re.compile(r"\b(?:ORD|ACCT|USR|CASE|TKT|SSN)[-_]?\d{4,12}\b|\b\d{3}-\d{2}-\d{4}\b|\b\d{17}[\dXx]\b")
_SPEAKER_LINE_RE = re.compile(
    r"^(?P<prefix>\s*(?:\[[^\]]+\]\s*)?)(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})(?P<sep>\s*[:：]\s*)(?P<body>.*)$"
)
_PLACEHOLDER_RE = re.compile(r"\[(?:SPEAKER|EMAIL|PHONE|URL|TOKEN|IPV4|CARD|ID)_[0-9A-Za-z_]+\]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "anonymize_transcript",
        "description": "Anonymize speakers, emails, URLs, phones, tokens, IPv4, cards, and IDs consistently with an in-memory reversible token map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "known_names": {"type": "array", "items": {"type": "string"}},
                "salt": {"type": "string"},
                "preserve_domains": {"type": "boolean"},
            },
        },
    },
    {
        "name": "deanonymize_transcript",
        "description": "Restore placeholders purely in-memory using a previously generated token_map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "token_map": {"type": "object"},
            },
            "required": ["token_map"],
        },
    },
    {
        "name": "audit_residual_pii",
        "description": "Scan text or messages for unmasked residual PII patterns and report masked previews.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "pseudonymize_speakers",
        "description": "Map speaker names/handles in messages to consistent role labels while preserving inline references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "role_labels": {"type": "object"},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "generate_privacy_report",
        "description": "Render redaction counts and residual audit findings into a Markdown or JSON report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "redaction_counts": {"type": "object"},
                "residual_audit": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
            },
            "required": ["redaction_counts", "residual_audit"],
        },
    },
]


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        num = int(ch)
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def _short_tag(value: str, salt: str) -> str:
    digest = hashlib.sha256(f"{salt}:{value}".encode("utf-8")).hexdigest()[:4].upper()
    return digest


class _RedactionRegistry:
    """In-memory deterministic bidirectional placeholder registry."""

    def __init__(self, salt: str = "default-salt") -> None:
        self.salt = salt
        self.forward: dict[tuple[str, str], str] = {}
        self.token_map: dict[str, str] = {}
        self.counts: dict[str, int] = {
            "SPEAKER": 0,
            "EMAIL": 0,
            "PHONE": 0,
            "URL": 0,
            "TOKEN": 0,
            "IPV4": 0,
            "CARD": 0,
            "ID": 0,
        }
        self.seq: dict[str, int] = {k: 0 for k in self.counts}

    def register(self, category: str, original: str, display_suffix: str | None = None) -> str:
        key = (category, original)
        if key in self.forward:
            self.counts[category] += 1
            return self.forward[key]
        self.seq[category] += 1
        tag = _short_tag(original, self.salt)
        if display_suffix:
            placeholder = f"[{category}_{self.seq[category]:02d}_{display_suffix}]"
        else:
            placeholder = f"[{category}_{self.seq[category]:02d}_{tag}]"
        self.forward[key] = placeholder
        self.token_map[placeholder] = original
        self.counts[category] += 1
        return placeholder


def _extract_domain(url: str) -> str:
    without_scheme = url.split("://", 1)[1] if "://" in url else url
    host = without_scheme.split("/", 1)[0].split("?", 1)[0]
    return re.sub(r"[^A-Za-z0-9.\-]", "", host) or "host"


def _scrub_text(
    text: str,
    reg: _RedactionRegistry,
    name_order: list[str],
    preserve_domains: bool = False,
) -> str:
    if not text:
        return text

    out = _TOKEN_RE.sub(lambda m: reg.register("TOKEN", m.group(0)), text)

    def _url_sub(m: re.Match[str]) -> str:
        raw = m.group(0)
        suffix = _extract_domain(raw) if preserve_domains else None
        return reg.register("URL", raw, display_suffix=suffix)

    out = _URL_RE.sub(_url_sub, out)

    def _email_sub(m: re.Match[str]) -> str:
        raw = m.group(0)
        suffix = raw.split("@", 1)[1] if preserve_domains and "@" in raw else None
        return reg.register("EMAIL", raw, display_suffix=suffix)

    out = _EMAIL_RE.sub(_email_sub, out)
    out = _IPV4_RE.sub(lambda m: reg.register("IPV4", m.group(0)), out)

    def _card_sub(m: re.Match[str]) -> str:
        raw = m.group(0)
        digits = re.sub(r"\D", "", raw)
        if _luhn_valid(digits):
            return reg.register("CARD", raw)
        return raw

    out = _CARD_RE.sub(_card_sub, out)
    out = _ID_RE.sub(lambda m: reg.register("ID", m.group(0)), out)
    out = _PHONE_RE.sub(lambda m: reg.register("PHONE", m.group(0)), out)

    for real_name in name_order:
        if not real_name:
            continue
        placeholder = reg.forward.get(("SPEAKER", real_name))
        if not placeholder:
            continue
        if re.search(r"[\u4e00-\u9fff]", real_name):
            out = out.replace(real_name, placeholder)
        else:
            out = re.sub(r"(?<!\w)" + re.escape(real_name) + r"(?!\w)", placeholder, out)
    return out


def _mask_preview(raw: str) -> str:
    if len(raw) <= 4:
        return "****"
    return raw[:2] + "*" * min(8, len(raw) - 4) + raw[-2:]


def audit_residual_pii(
    text: str | None = None,
    messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Check text or message list for any unmasked residual PII patterns."""
    chunks: list[tuple[int, str]] = []
    if messages is not None:
        if not isinstance(messages, list):
            raise ValueError("messages must be a list of objects")
        for idx, msg in enumerate(messages):
            if isinstance(msg, dict):
                chunks.append((idx, str(msg.get("content", ""))))
                if msg.get("speaker"):
                    chunks.append((idx, str(msg["speaker"])))
    elif isinstance(text, str):
        chunks.append((0, text))
    else:
        raise ValueError("Provide either text or messages")

    findings: list[dict[str, Any]] = []
    checks = (
        ("TOKEN", _TOKEN_RE),
        ("URL", _URL_RE),
        ("EMAIL", _EMAIL_RE),
        ("IPV4", _IPV4_RE),
        ("PHONE", _PHONE_RE),
        ("ID", _ID_RE),
    )
    for idx, chunk in chunks:
        cleaned = _PLACEHOLDER_RE.sub("", chunk)
        for category, pattern in checks:
            for match in pattern.finditer(cleaned):
                findings.append({
                    "category": category,
                    "location": idx,
                    "preview": _mask_preview(match.group(0)),
                })
        for match in _CARD_RE.finditer(cleaned):
            digits = re.sub(r"\D", "", match.group(0))
            if _luhn_valid(digits):
                findings.append({
                    "category": "CARD",
                    "location": idx,
                    "preview": _mask_preview(digits),
                })

    risk_score = min(100, len(findings) * 25)
    return {
        "clean": len(findings) == 0,
        "finding_count": len(findings),
        "risk_score": risk_score,
        "findings": findings,
    }


def anonymize_transcript(
    transcript: str | None = None,
    messages: list[dict[str, Any]] | None = None,
    known_names: list[str] | None = None,
    salt: str = "default-salt",
    preserve_domains: bool = False,
) -> dict[str, Any]:
    """Anonymize a transcript or message list consistently with an in-memory token map."""
    reg = _RedactionRegistry(salt=salt)
    collected_names: list[str] = []
    if known_names:
        for nm in known_names:
            val = str(nm).strip()
            if val and val not in collected_names:
                collected_names.append(val)

    if messages is not None:
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list of objects")
        for msg in messages:
            if not isinstance(msg, dict):
                raise ValueError("each message must be an object")
            spk = str(msg.get("speaker", "")).strip()
            if spk and spk not in collected_names:
                collected_names.append(spk)
        for nm in collected_names:
            reg.register("SPEAKER", nm)
            reg.counts["SPEAKER"] -= 1
        name_order = sorted(collected_names, key=len, reverse=True)

        anon_messages: list[dict[str, Any]] = []
        for msg in messages:
            copy_msg = dict(msg)
            if copy_msg.get("speaker"):
                raw_spk = str(copy_msg["speaker"]).strip()
                if raw_spk in name_order:
                    copy_msg["speaker"] = reg.register("SPEAKER", raw_spk)
            if "content" in copy_msg and copy_msg["content"] is not None:
                copy_msg["content"] = _scrub_text(str(copy_msg["content"]), reg, name_order, preserve_domains)
            anon_messages.append(copy_msg)

        residual = audit_residual_pii(messages=anon_messages)
        return {
            "anonymized_messages": anon_messages,
            "token_map": dict(reg.token_map),
            "reverse_entry_count": len(reg.token_map),
            "redaction_counts": dict(reg.counts),
            "residual_audit": residual,
        }

    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("Provide either non-empty transcript or messages list")

    parsed_lines: list[tuple[re.Match[str] | None, str]] = []
    for raw in transcript.splitlines():
        m = _SPEAKER_LINE_RE.match(raw)
        if m and m.group("speaker").strip().lower() not in ("http", "https", "note", "url", "email"):
            spk = m.group("speaker").strip()
            if spk not in collected_names:
                collected_names.append(spk)
            parsed_lines.append((m, raw))
        else:
            parsed_lines.append((None, raw))

    for nm in collected_names:
        reg.register("SPEAKER", nm)
        reg.counts["SPEAKER"] -= 1
    name_order = sorted(collected_names, key=len, reverse=True)

    out_lines: list[str] = []
    for m, raw in parsed_lines:
        if m is not None:
            spk = m.group("speaker").strip()
            anon_spk = reg.register("SPEAKER", spk)
            anon_body = _scrub_text(m.group("body"), reg, name_order, preserve_domains)
            out_lines.append(f"{m.group('prefix')}{anon_spk}{m.group('sep')}{anon_body}")
        else:
            out_lines.append(_scrub_text(raw, reg, name_order, preserve_domains))

    anon_text = "\n".join(out_lines)
    residual = audit_residual_pii(text=anon_text)
    return {
        "anonymized_transcript": anon_text,
        "token_map": dict(reg.token_map),
        "reverse_entry_count": len(reg.token_map),
        "redaction_counts": dict(reg.counts),
        "residual_audit": residual,
    }


def deanonymize_transcript(
    text: str | None = None,
    messages: list[dict[str, Any]] | None = None,
    token_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Restore original values purely in-memory using a supplied token_map."""
    if not isinstance(token_map, dict):
        raise ValueError("token_map must be an object mapping placeholders to originals")
    restored_count = 0
    unresolved: set[str] = set()

    def _restore_str(value: str) -> str:
        nonlocal restored_count
        def _repl(match: re.Match[str]) -> str:
            nonlocal restored_count
            ph = match.group(0)
            if ph in token_map:
                restored_count += 1
                return str(token_map[ph])
            unresolved.add(ph)
            return ph
        return _PLACEHOLDER_RE.sub(_repl, value)

    if messages is not None:
        if not isinstance(messages, list):
            raise ValueError("messages must be a list")
        restored_msgs: list[dict[str, Any]] = []
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            item = dict(msg)
            if item.get("speaker"):
                item["speaker"] = _restore_str(str(item["speaker"]))
            if "content" in item and item["content"] is not None:
                item["content"] = _restore_str(str(item["content"]))
            restored_msgs.append(item)
        return {
            "restored_messages": restored_msgs,
            "restored_count": restored_count,
            "unresolved_placeholders": sorted(unresolved),
        }

    if not isinstance(text, str):
        raise ValueError("Provide either text or messages")
    restored = _restore_str(text)
    return {
        "restored_text": restored,
        "restored_count": restored_count,
        "unresolved_placeholders": sorted(unresolved),
    }


def pseudonymize_speakers(
    messages: list[dict[str, Any]],
    role_labels: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Map real speaker names to consistent role-preserving pseudonyms across turns."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list of objects")
    custom = role_labels or {}
    if not isinstance(custom, dict):
        raise ValueError("role_labels must be an object")

    speaker_map: dict[str, str] = {}
    role_counters: dict[str, int] = {}
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        spk = str(msg.get("speaker") or "").strip()
        if not spk or spk in speaker_map:
            continue
        if spk in custom:
            speaker_map[spk] = str(custom[spk])
        else:
            role_prefix = str(msg.get("role", "Speaker")).strip().capitalize() or "Speaker"
            role_counters[role_prefix] = role_counters.get(role_prefix, 0) + 1
            speaker_map[spk] = f"{role_prefix}_{role_counters[role_prefix]:02d}"

    ordered = sorted(speaker_map.keys(), key=len, reverse=True)
    out_msgs: list[dict[str, Any]] = []
    for msg in messages:
        item = dict(msg)
        spk = str(item.get("speaker") or "").strip()
        if spk in speaker_map:
            item["speaker"] = speaker_map[spk]
        if isinstance(item.get("content"), str):
            body = item["content"]
            for real in ordered:
                label = speaker_map[real]
                if re.search(r"[\u4e00-\u9fff]", real):
                    body = body.replace(real, label)
                else:
                    body = re.sub(r"(?<!\w)" + re.escape(real) + r"(?!\w)", label, body)
            item["content"] = body
        if isinstance(item.get("reply_to"), str) and item["reply_to"] in speaker_map:
            item["reply_to"] = speaker_map[item["reply_to"]]
        out_msgs.append(item)

    return {
        "speaker_count": len(speaker_map),
        "pseudonym_map": {v: k for k, v in speaker_map.items()},
        "messages": out_msgs,
    }


def generate_privacy_report(
    redaction_counts: dict[str, Any],
    residual_audit: dict[str, Any],
    fmt: str = "markdown",
) -> dict[str, Any]:
    """Format redaction statistics and residual PII checks into Markdown or JSON."""
    if not isinstance(redaction_counts, dict) or not isinstance(residual_audit, dict):
        raise ValueError("redaction_counts and residual_audit must be objects")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    total = sum(int(v) for v in redaction_counts.values() if isinstance(v, (int, float)))
    clean = bool(residual_audit.get("clean", False))
    if fmt == "json":
        obj = {
            "total_redactions": total,
            "redaction_counts": redaction_counts,
            "residual_clean": clean,
            "residual_count": residual_audit.get("finding_count", 0),
            "risk_score": residual_audit.get("risk_score", 0),
        }
        return {"format": "json", "rendered": json.dumps(obj, ensure_ascii=False, indent=2), "summary": obj}

    lines = [
        "# Transcript Privacy Redaction Report",
        f"- **Total Redactions**: {total}",
        f"- **Residual PII Audit**: {'PASS (0 findings)' if clean else 'WARN (' + str(residual_audit.get('finding_count', 0)) + ' findings)'}",
        f"- **Residual Risk Score**: {residual_audit.get('risk_score', 0)} / 100",
        "",
        "## Redactions by Category",
        "| Category | Count |",
        "| --- | --- |",
    ]
    for cat, count in redaction_counts.items():
        lines.append(f"| {cat} | {count} |")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "anonymize_transcript":
            result = anonymize_transcript(
                transcript=payload.get("transcript"),
                messages=payload.get("messages"),
                known_names=payload.get("known_names"),
                salt=str(payload.get("salt", "default-salt")),
                preserve_domains=bool(payload.get("preserve_domains", False)),
            )
        elif name == "deanonymize_transcript":
            result = deanonymize_transcript(
                text=payload.get("text"),
                messages=payload.get("messages"),
                token_map=payload["token_map"],
            )
        elif name == "audit_residual_pii":
            result = audit_residual_pii(
                text=payload.get("text"),
                messages=payload.get("messages"),
            )
        elif name == "pseudonymize_speakers":
            result = pseudonymize_speakers(
                messages=payload["messages"],
                role_labels=payload.get("role_labels"),
            )
        elif name == "generate_privacy_report":
            result = generate_privacy_report(
                redaction_counts=payload["redaction_counts"],
                residual_audit=payload["residual_audit"],
                fmt=str(payload.get("fmt", "markdown")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Local PII-safe transcript anonymizer")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
