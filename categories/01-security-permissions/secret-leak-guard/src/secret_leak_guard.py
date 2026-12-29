"""Pure-stdlib Shannon entropy and token prefix secret scanner and redactor."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-secret-leak-guard"

# Patterns built dynamically to avoid literal secret-like triggers in source.
_PREFIX_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("ai_api_key", "critical", re.compile(r"\b" + "sk" + r"-[A-Za-z0-9_-]{20,}\b")),
    ("github_token", "critical", re.compile(r"\b(?:" + "ghp" + r"|" + "gho" + r"|" + "ghu" + r")_[A-Za-z0-9]{20,}\b")),
    ("github_pat", "critical", re.compile(r"\b" + "github_pat" + r"_[A-Za-z0-9_]{24,}\b")),
    ("aws_access_key", "critical", re.compile(r"\b" + "AK" + r"IA[0-9A-Z]{16}\b")),
    ("slack_token", "high", re.compile(r"\b" + "xox" + r"[baprs]-[A-Za-z0-9-]{16,}\b")),
    ("google_api_key", "high", re.compile(r"\b" + "AI" + r"za[0-9A-Za-z_-]{30,}\b")),
    ("private_key_header", "critical", re.compile("-----BEGIN " + r"[A-Z0-9 ]{0,24}KEY-----")),
    ("jwt_token", "high", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{8,}\b")),
    ("bearer_header", "high", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{24,}")),
    ("generic_assignment", "medium", re.compile(
        r"(?i)\b(?:api[_-]?key|secret|password|passwd|auth[_-]?token|access[_-]?token)\s*[:=]\s*['\"]?([A-Za-z0-9_+/=-]{16,})['\"]?"
    )),
]

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_CANDIDATE_RE = re.compile(r"[A-Za-z0-9_+/=-]{16,}")
_URL_PREFIXES = ("http://", "https://", "git://")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_secrets",
        "description": "Scan text, diffs, or configs using token prefixes and Shannon entropy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Input prompt, diff, or config text."},
                "entropy_threshold": {"type": "number", "description": "Minimum bits/char for generic high-entropy tokens."},
                "min_token_length": {"type": "integer", "description": "Minimum token length for entropy scan."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "redact_secrets",
        "description": "Redact detected secrets with placeholders or partial masks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Input text to redact."},
                "mode": {"type": "string", "enum": ["placeholder", "mask"], "description": "Redaction mode."},
                "entropy_threshold": {"type": "number", "description": "Minimum bits/char threshold."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "calculate_entropy",
        "description": "Compute Shannon entropy and character class stats for a string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string", "description": "Candidate string."},
            },
            "required": ["value"],
        },
    },
]


def shannon_entropy(value: str) -> float:
    """Compute Shannon entropy in bits per character."""
    if not value:
        return 0.0
    counts = Counter(value)
    length = len(value)
    return round(-sum((c / length) * math.log2(c / length) for c in counts.values()), 4)


def calculate_entropy(value: str) -> dict[str, Any]:
    """Return Shannon entropy and character-class metadata."""
    if not isinstance(value, str):
        raise ValueError("value must be a string")
    ent = shannon_entropy(value)
    classes = {
        "upper": any(c.isupper() for c in value),
        "lower": any(c.islower() for c in value),
        "digit": any(c.isdigit() for c in value),
        "symbol": any(not c.isalnum() for c in value),
    }
    class_count = sum(1 for v in classes.values() if v)
    classification = "high" if ent >= 4.0 and len(value) >= 16 and class_count >= 3 else (
        "medium" if ent >= 3.4 and len(value) >= 12 else "low"
    )
    return {
        "length": len(value),
        "entropy": ent,
        "char_classes": classes,
        "class_count": class_count,
        "classification": classification,
    }


def _fingerprint(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()[:12]


def _mask_preview(secret: str) -> str:
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:3]}...{secret[-3:]}"


def _looks_like_benign_token(token: str, line: str, start: int) -> bool:
    if _UUID_RE.match(token):
        return True
    prefix = line[:start]
    if any(u in prefix[-48:] for u in _URL_PREFIXES) and "/" in line[start - 1 : start + 1]:
        return True
    if token.isalpha() or token.isdigit():
        return True
    # Pure snake_case identifiers are usually code symbols, not secrets.
    if re.match(r"^[a-z][a-z0-9_]+$", token) and "_" in token:
        return True
    return False


def _find_matches(
    text: str,
    entropy_threshold: float = 3.8,
    min_token_length: int = 20,
) -> list[dict[str, Any]]:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if entropy_threshold <= 0:
        raise ValueError("entropy_threshold must be > 0")
    if min_token_length < 8:
        raise ValueError("min_token_length must be >= 8")

    matches: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []

    def overlaps(s: int, e: int) -> bool:
        return any(not (e <= os_ or s >= oe) for os_, oe in occupied)

    offset = 0
    for lineno, line in enumerate(text.splitlines(keepends=True), start=1):
        stripped_line = line.rstrip("\r\n")
        in_diff_add = stripped_line.startswith("+") and not stripped_line.startswith("+++")

        for kind, severity, pat in _PREFIX_PATTERNS:
            for m in pat.finditer(stripped_line):
                span_start = offset + (m.start(1) if m.lastindex else m.start())
                span_end = offset + (m.end(1) if m.lastindex else m.end())
                val = m.group(1) if m.lastindex else m.group(0)
                if overlaps(span_start, span_end):
                    continue
                occupied.append((span_start, span_end))
                matches.append({
                    "kind": kind,
                    "severity": severity,
                    "line": lineno,
                    "start": span_start,
                    "end": span_end,
                    "entropy": shannon_entropy(val),
                    "fingerprint": _fingerprint(val),
                    "preview": _mask_preview(val),
                    "in_diff_addition": in_diff_add,
                })

        for m in _CANDIDATE_RE.finditer(stripped_line):
            val = m.group(0)
            if len(val) < min_token_length:
                continue
            span_start = offset + m.start()
            span_end = offset + m.end()
            if overlaps(span_start, span_end):
                continue
            if _looks_like_benign_token(val, stripped_line, m.start()):
                continue
            ent = shannon_entropy(val)
            class_count = sum([
                any(c.isupper() for c in val),
                any(c.islower() for c in val),
                any(c.isdigit() for c in val),
            ])
            if ent >= entropy_threshold and class_count >= 2:
                occupied.append((span_start, span_end))
                matches.append({
                    "kind": "high_entropy_token",
                    "severity": "medium",
                    "line": lineno,
                    "start": span_start,
                    "end": span_end,
                    "entropy": ent,
                    "fingerprint": _fingerprint(val),
                    "preview": _mask_preview(val),
                    "in_diff_addition": in_diff_add,
                })

        offset += len(line)

    matches.sort(key=lambda item: item["start"])
    return matches


def scan_secrets(
    text: str,
    entropy_threshold: float = 3.8,
    min_token_length: int = 20,
) -> dict[str, Any]:
    """Scan text for leaked secrets and return structured findings."""
    findings = _find_matches(text, entropy_threshold=entropy_threshold, min_token_length=min_token_length)
    severities = {f["severity"] for f in findings}
    risk_level = (
        "critical" if "critical" in severities
        else "high" if "high" in severities
        else "medium" if "medium" in severities
        else "none"
    )
    return {
        "total_findings": len(findings),
        "risk_level": risk_level,
        "findings": findings,
    }


def redact_secrets(
    text: str,
    mode: str = "placeholder",
    entropy_threshold: float = 3.8,
    min_token_length: int = 20,
) -> dict[str, Any]:
    """Redact all detected secrets in text using placeholders or partial masks."""
    if mode not in ("placeholder", "mask"):
        raise ValueError("mode must be 'placeholder' or 'mask'")
    findings = _find_matches(text, entropy_threshold=entropy_threshold, min_token_length=min_token_length)
    parts: list[str] = []
    cursor = 0
    for item in findings:
        parts.append(text[cursor : item["start"]])
        raw = text[item["start"] : item["end"]]
        if mode == "placeholder":
            parts.append(f"[REDACTED:{item['kind'].upper()}:{item['fingerprint'][:6]}]")
        else:
            parts.append(_mask_preview(raw))
        cursor = item["end"]
    parts.append(text[cursor:])
    return {
        "redacted_text": "".join(parts),
        "replacement_count": len(findings),
        "mode": mode,
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "scan_secrets":
            return {"ok": True, "result": scan_secrets(
                args["text"],
                float(args.get("entropy_threshold", 3.8)),
                int(args.get("min_token_length", 20)),
            )}
        if tool_name == "redact_secrets":
            return {"ok": True, "result": redact_secrets(
                args["text"],
                str(args.get("mode", "placeholder")),
                float(args.get("entropy_threshold", 3.8)),
            )}
        if tool_name == "calculate_entropy":
            return {"ok": True, "result": calculate_entropy(args["value"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Secret entropy scanner and redactor")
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
