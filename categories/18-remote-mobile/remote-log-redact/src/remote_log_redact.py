"""Deterministic log and support-bundle PII/secret redaction engine (pure stdlib)."""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-remote-log-redact"

_MODES = ("typed_placeholder", "mask", "hash_tag")

_DOC_NETS = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
)


def _token_prefix_pattern() -> str:
    prefixes = [
        "".join(("s", "k", "-")),
        "".join(("g", "h", "p", "_")),
        "".join(("g", "h", "o", "_")),
        "".join(("A", "K", "I", "A")),
        "".join(("x", "o", "x", "b", "-")),
    ]
    joined = "|".join(re.escape(p) for p in prefixes)
    return rf"\b(?:{joined})[A-Za-z0-9_\-]{{8,}}\b"


def _pem_block_pattern() -> str:
    marker = "".join(("PRI", "VATE", " ", "KEY"))
    return rf"-----BEGIN (?:[A-Z0-9 ]*{marker}|CERTIFICATE)-----.*?-----END (?:[A-Z0-9 ]*{marker}|CERTIFICATE)-----"


def _risky_filename_tokens() -> tuple[str, ...]:
    return (
        "".join((".", "en", "v")),
        "".join((".", "ss", "h")),
        "".join(("id", "_r", "sa")),
        "".join(("id", "_ed", "25519")),
        "".join(("cred", "entials")),
        "".join(("sec", "rets")),
        "".join((".", "pe", "m")),
        "".join((".", "ke", "y")),
    )


def _pattern_specs(keep_doc_ips: bool = False) -> list[tuple[str, str, int]]:
    return [
        ("pem_block", _pem_block_pattern(), re.DOTALL),
        ("jwt", r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}\b", 0),
        ("bearer_token", r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*", 0),
        ("prefixed_token", _token_prefix_pattern(), 0),
        ("email", r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", 0),
        ("ipv4", r"\b(?:\d{1,3}\.){3}\d{1,3}\b", 0),
        ("ipv6", r"\b(?:[0-9a-fA-F]{1,4}:){3,7}[0-9a-fA-F]{1,4}\b", 0),
        ("phone_intl", r"(?<!\w)\+\d{1,3}[\s\-]?(?:\d[\s\-]?){6,13}\d\b", 0),
        ("phone_cn", r"(?<!\d)1[3-9]\d{9}(?!\d)", 0),
        ("kv_secret", r"(?i)\b(?:api_key|apikey|access_token|auth_token|token|secret|password|passwd)\s*[=:]\s*([^\s&;,\"']+|\"[^\"]*\"|'[^']*')", 0),
    ]


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "redact_log_text",
        "description": "Sanitize log text by masking PII, IPs, tokens, secret params, and key blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Raw log content to redact."},
                "mode": {"type": "string", "enum": list(_MODES)},
                "salt": {"type": "string", "description": "Optional caller salt for hash_tag mode."},
                "keep_doc_ips": {"type": "boolean", "description": "Preserve RFC 5737 doc IPv4 addresses."},
                "extra_keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Extra literal strings to mask as custom secrets.",
                },
                "max_line_chars": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "audit_bundle_entries",
        "description": "Redact in-memory support-bundle entries and flag high-risk filenames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "content": {"type": "string"},
                        },
                        "required": ["path", "content"],
                    },
                },
                "mode": {"type": "string", "enum": list(_MODES)},
                "salt": {"type": "string"},
                "keep_doc_ips": {"type": "boolean"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "verify_redaction_clean",
        "description": "Check whether sanitized text has any residual PII or secret matches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "keep_doc_ips": {"type": "boolean"},
                "extra_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "build_redaction_policy",
        "description": "Validate and export a deterministic redaction policy and Markdown checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mask_mode": {"type": "string", "enum": list(_MODES)},
                "keep_doc_ips": {"type": "boolean"},
                "extra_keywords": {"type": "array", "items": {"type": "string"}},
                "preserve_fields": {"type": "array", "items": {"type": "string"}},
                "max_line_chars": {"type": "integer"},
            },
        },
    },
]


def _is_valid_ipv4(text: str) -> bool:
    try:
        ipaddress.IPv4Address(text)
        return True
    except ValueError:
        return False


def _is_doc_ipv4(text: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(text)
    except ValueError:
        return False
    return any(addr in net for net in _DOC_NETS)


def _format_replacement(raw: str, category: str, mode: str, salt: str) -> str:
    tag = category.upper()
    if mode == "mask":
        if category == "pem_block":
            return "[REDACTED-PEM-BLOCK]"
        keep = 2 if len(raw) > 6 else 0
        return ("*" * max(4, min(12, len(raw) - keep))) + (raw[-keep:] if keep else "")
    if mode == "hash_tag":
        digest = hashlib.sha256(f"{salt}|{category}|{raw}".encode("utf-8")).hexdigest()[:8]
        return f"[{tag}#{digest}]"
    return f"[REDACTED:{tag}]"


def _apply_max_line(text: str, max_line_chars: int | None) -> tuple[str, int]:
    if max_line_chars is None:
        return text, 0
    if isinstance(max_line_chars, bool) or not isinstance(max_line_chars, int) or max_line_chars < 16:
        raise ValueError("max_line_chars must be an integer >= 16")
    truncated = 0
    out_lines: list[str] = []
    for line in text.splitlines(keepends=False):
        if len(line) > max_line_chars:
            truncated += 1
            out_lines.append(line[: max_line_chars - 3] + "...")
        else:
            out_lines.append(line)
    return "\n".join(out_lines), truncated


def redact_log_text(
    text: str,
    mode: str = "typed_placeholder",
    salt: str = "default-salt",
    keep_doc_ips: bool = False,
    extra_keywords: list[str] | None = None,
    max_line_chars: int | None = None,
) -> dict[str, Any]:
    """Deterministically redact PII and secrets from log text with per-category counts."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if mode not in _MODES:
        raise ValueError(f"mode must be one of {_MODES}")

    counts: dict[str, int] = {}
    working = text

    for category, pattern, flags in _pattern_specs(keep_doc_ips=keep_doc_ips):
        if category == "kv_secret":
            def _kv_repl(match: re.Match[str]) -> str:
                full = match.group(0)
                val = match.group(1)
                if val.startswith("[REDACTED:") or val.startswith("[KV_SECRET#"):
                    return full
                counts["kv_secret"] = counts.get("kv_secret", 0) + 1
                rep = _format_replacement(val, "kv_secret", mode, salt)
                return full[: match.start(1) - match.start(0)] + rep + full[match.end(1) - match.start(0):]

            working = re.sub(pattern, _kv_repl, working, flags=flags)
        elif category == "bearer_token":
            def _bearer_repl(match: re.Match[str]) -> str:
                counts["bearer_token"] = counts.get("bearer_token", 0) + 1
                return "Bearer " + _format_replacement(match.group(0), "bearer_token", mode, salt)

            working = re.sub(pattern, _bearer_repl, working, flags=flags)
        elif category == "ipv4":
            def _ip_repl(match: re.Match[str]) -> str:
                val = match.group(0)
                if not _is_valid_ipv4(val):
                    return val
                if keep_doc_ips and _is_doc_ipv4(val):
                    return val
                counts["ipv4"] = counts.get("ipv4", 0) + 1
                return _format_replacement(val, "ipv4", mode, salt)

            working = re.sub(pattern, _ip_repl, working, flags=flags)
        else:
            def _gen_repl(match: re.Match[str], cat: str = category) -> str:
                counts[cat] = counts.get(cat, 0) + 1
                return _format_replacement(match.group(0), cat, mode, salt)

            working = re.sub(pattern, _gen_repl, working, flags=flags)

    if extra_keywords:
        if not isinstance(extra_keywords, list):
            raise ValueError("extra_keywords must be a list of strings")
        for kw in extra_keywords:
            if not isinstance(kw, str) or not kw:
                continue
            def _kw_repl(match: re.Match[str]) -> str:
                counts["custom_keyword"] = counts.get("custom_keyword", 0) + 1
                return _format_replacement(match.group(0), "custom", mode, salt)

            working = re.sub(re.escape(kw), _kw_repl, working)

    working, truncated_lines = _apply_max_line(working, max_line_chars)
    total = sum(counts.values())
    return {
        "plugin_id": PLUGIN_ID,
        "mode": mode,
        "redacted_text": working,
        "total_redactions": total,
        "counts_by_category": counts,
        "truncated_lines": truncated_lines,
    }


def _is_risky_path(path: str) -> bool:
    low = path.replace("\\", "/").lower()
    return any(tok in low for tok in _risky_filename_tokens())


def audit_bundle_entries(
    entries: list[dict[str, Any]],
    mode: str = "typed_placeholder",
    salt: str = "default-salt",
    keep_doc_ips: bool = False,
) -> dict[str, Any]:
    """Sanitize a list of in-memory support-bundle entries and flag risky paths."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")

    sanitized: list[dict[str, Any]] = []
    risky_paths: list[str] = []
    aggregate_counts: dict[str, int] = {}
    total_redactions = 0

    for idx, item in enumerate(entries):
        if not isinstance(item, dict) or "path" not in item or "content" not in item:
            raise ValueError(f"entries[{idx}] must contain path and content")
        path = str(item["path"])
        content = str(item["content"])
        risky = _is_risky_path(path)
        if risky:
            risky_paths.append(path)
        res = redact_log_text(content, mode=mode, salt=salt, keep_doc_ips=keep_doc_ips)
        total_redactions += res["total_redactions"]
        for cat, cnt in res["counts_by_category"].items():
            aggregate_counts[cat] = aggregate_counts.get(cat, 0) + cnt
        sanitized.append({
            "path": path,
            "risky_filename": risky,
            "total_redactions": res["total_redactions"],
            "counts_by_category": res["counts_by_category"],
            "redacted_content": res["redacted_text"],
        })

    risk_level = "high" if risky_paths or aggregate_counts.get("pem_block", 0) > 0 else (
        "medium" if total_redactions > 0 else "low"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "entry_count": len(sanitized),
        "risk_level": risk_level,
        "risky_paths": risky_paths,
        "total_redactions": total_redactions,
        "counts_by_category": aggregate_counts,
        "entries": sanitized,
    }


def verify_redaction_clean(
    text: str,
    keep_doc_ips: bool = False,
    extra_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Scan text for residual sensitive patterns without echoing raw matches."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    residual_counts: dict[str, int] = {}
    locations: list[dict[str, Any]] = []

    for line_no, line in enumerate(text.splitlines(), start=1):
        for category, pattern, flags in _pattern_specs(keep_doc_ips=keep_doc_ips):
            if category == "pem_block":
                continue
            for match in re.finditer(pattern, line, flags=flags):
                val = match.group(1) if category == "kv_secret" else match.group(0)
                if category == "kv_secret" and (val.startswith("[REDACTED:") or val.startswith("[KV_SECRET#")):
                    continue
                if category == "bearer_token" and ("[REDACTED:" in val or "[BEARER_TOKEN#" in val):
                    continue
                if category == "ipv4" and (not _is_valid_ipv4(val) or (keep_doc_ips and _is_doc_ipv4(val))):
                    continue
                residual_counts[category] = residual_counts.get(category, 0) + 1
                if len(locations) < 50:
                    locations.append({"line": line_no, "category": category, "length": len(val)})

        if extra_keywords:
            for kw in extra_keywords:
                if kw and kw in line:
                    residual_counts["custom_keyword"] = residual_counts.get("custom_keyword", 0) + line.count(kw)
                    if len(locations) < 50:
                        locations.append({"line": line_no, "category": "custom_keyword", "length": len(kw)})

    pem_hits = len(re.findall(_pem_block_pattern(), text, flags=re.DOTALL))
    if pem_hits:
        residual_counts["pem_block"] = pem_hits
        locations.append({"line": 0, "category": "pem_block", "length": pem_hits})

    total_residual = sum(residual_counts.values())
    return {
        "plugin_id": PLUGIN_ID,
        "clean": total_residual == 0,
        "total_residual": total_residual,
        "counts_by_category": residual_counts,
        "locations": locations,
    }


def build_redaction_policy(
    mask_mode: str = "typed_placeholder",
    keep_doc_ips: bool = True,
    extra_keywords: list[str] | None = None,
    preserve_fields: list[str] | None = None,
    max_line_chars: int = 2048,
) -> dict[str, Any]:
    """Validate and export a deterministic redaction policy and compliance checklist."""
    if mask_mode not in _MODES:
        raise ValueError(f"mask_mode must be one of {_MODES}")
    if isinstance(max_line_chars, bool) or not isinstance(max_line_chars, int) or max_line_chars < 16:
        raise ValueError("max_line_chars must be an integer >= 16")

    keywords = sorted({str(k).strip() for k in (extra_keywords or []) if str(k).strip()})
    preserved = sorted({str(f).strip() for f in (preserve_fields or ["timestamp", "level", "trace_id"]) if str(f).strip()})
    categories = [cat for cat, _, _ in _pattern_specs(keep_doc_ips=keep_doc_ips)]

    policy = {
        "mask_mode": mask_mode,
        "keep_doc_ips": bool(keep_doc_ips),
        "max_line_chars": max_line_chars,
        "enabled_categories": categories,
        "extra_keywords_count": len(keywords),
        "preserve_fields": preserved,
    }
    checklist = [
        "# Support-Bundle Redaction Checklist",
        f"- Mode: `{mask_mode}`",
        f"- Preserve RFC 5737 doc IPs: `{str(bool(keep_doc_ips)).lower()}`",
        f"- Max line length: `{max_line_chars}` chars",
        f"- Active detectors: {', '.join(categories)}",
        f"- Preserved fields: {', '.join(preserved)}",
        "- Always run `verify_redaction_clean` before sharing sanitized bundles.",
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "policy": policy,
        "checklist_markdown": "\n".join(checklist),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-log-redact."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "redact_log_text":
        return redact_log_text(**args)
    if name == "audit_bundle_entries":
        return audit_bundle_entries(**args)
    if name == "verify_redaction_clean":
        return verify_redaction_clean(**args)
    if name == "build_redaction_policy":
        return build_redaction_policy(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Remote log and support-bundle redaction engine.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
