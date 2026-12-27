"""Email HTML, SPF/DKIM & Deliverability Linter (superai-email-deliver-lint).

Pure Python 3.12 standard-library offline auditor checking email HTML hygiene,
SPF and DMARC DNS record syntax, and spam-trigger deliverability risk.
"""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-email-deliver-lint"
HTML_CLIP_LIMIT_BYTES = 102400

SPAM_PHRASES = (
    "act now",
    "limited time",
    "free money",
    "click here",
    "urgent action",
    "winner",
    "risk-free",
    "100% free",
    "guarantee",
    "claim your prize",
    "立即领取",
    "限时抢购",
    "免费中奖",
)

LOOKUP_MECHANISMS = ("include:", "a", "a:", "mx", "mx:", "exists:", "redirect=")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_email_html",
        "description": "Audit email HTML for inline CSS, dark-mode meta tags, image alt attributes, forbidden tags, clipping size, and unsubscribe links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_body": {"type": "string"},
                "email_kind": {"type": "string", "enum": ["transactional", "marketing", "digest"], "default": "transactional"},
            },
            "required": ["html_body"],
        },
    },
    {
        "name": "audit_spf_record",
        "description": "Validate a v=spf1 DNS TXT record string offline including DNS lookup budget (<=10) and qualifier safety.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "string"},
            },
            "required": ["record"],
        },
    },
    {
        "name": "audit_dmarc_record",
        "description": "Validate a v=DMARC1 DNS TXT record string including policy strength, alignment, pct, and reporting URIs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "string"},
            },
            "required": ["record"],
        },
    },
    {
        "name": "score_spam_risk",
        "description": "Score email subject and body deliverability risk across trigger phrases, caps ratio, punctuation, and link density.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "body_text": {"type": "string"},
                "has_plain_text_part": {"type": "boolean", "default": True},
                "link_count": {"type": "integer", "minimum": 0},
            },
            "required": ["subject", "body_text"],
        },
    },
]


class _EmailHTMLScanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.has_script = False
        self.has_form = False
        self.has_style_tag = False
        self.has_inline_style = False
        self.has_dark_meta = False
        self.has_viewport = False
        self.has_unsubscribe = False
        self.img_count = 0
        self.img_missing_alt = 0
        self.insecure_links = 0
        self.link_count = 0
        self.uses_flex_or_grid = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t == "script":
            self.has_script = True
        elif t == "form":
            self.has_form = True
        elif t == "style":
            self.has_style_tag = True
        elif t == "meta":
            name = attr_map.get("name", "").lower()
            content = attr_map.get("content", "").lower()
            if name in {"color-scheme", "supported-color-schemes"} and "dark" in content:
                self.has_dark_meta = True
            if name == "viewport":
                self.has_viewport = True
        elif t == "img":
            self.img_count += 1
            if "alt" not in attr_map or not attr_map["alt"].strip():
                self.img_missing_alt += 1
        elif t == "a":
            self.link_count += 1
            href = attr_map.get("href", "").strip().lower()
            if href.startswith("http://"):
                self.insecure_links += 1
            if "unsubscribe" in href or "optout" in href or "opt-out" in href:
                self.has_unsubscribe = True

        style_val = attr_map.get("style", "").lower()
        if style_val:
            self.has_inline_style = True
            if "display:flex" in style_val.replace(" ", "") or "display:grid" in style_val.replace(" ", ""):
                self.uses_flex_or_grid = True


def lint_email_html(
    html_body: str,
    email_kind: str = "transactional",
) -> dict[str, Any]:
    """Audit email HTML template for deliverability and client compatibility."""
    if not isinstance(html_body, str) or not html_body.strip():
        raise ValueError("html_body must be a non-empty string")
    kind = str(email_kind).strip().lower()
    if kind not in {"transactional", "marketing", "digest"}:
        raise ValueError(f"Unsupported email_kind: {email_kind!r}")

    scanner = _EmailHTMLScanner()
    scanner.feed(html_body)
    byte_size = len(html_body.encode("utf-8"))

    errors: list[str] = []
    warnings: list[str] = []

    if scanner.has_script:
        errors.append("remove <script> tags; email clients block scripting and penalize reputation")
    if scanner.has_form:
        warnings.append("avoid <form> elements; replace with HTTPS action buttons")
    if byte_size > HTML_CLIP_LIMIT_BYTES:
        errors.append(f"HTML size ({byte_size} bytes) exceeds 102400-byte clipping threshold")
    if scanner.has_style_tag and not scanner.has_inline_style:
        warnings.append("style block detected without inline styles; inline critical CSS for compatibility")
    if scanner.uses_flex_or_grid:
        warnings.append("CSS flex/grid layout found; prefer table-based layout for broad mail client support")
    if scanner.img_missing_alt > 0:
        warnings.append(f"{scanner.img_missing_alt} image(s) missing descriptive alt text")
    if scanner.insecure_links > 0:
        errors.append(f"{scanner.insecure_links} insecure http:// link(s) detected; upgrade to https://")
    if not scanner.has_dark_meta:
        warnings.append("missing <meta name='color-scheme' content='light dark'> hint")
    if not scanner.has_viewport:
        warnings.append("missing responsive viewport meta tag")
    if kind in {"marketing", "digest"} and not scanner.has_unsubscribe:
        errors.append(f"{kind} email missing unsubscribe link")

    score = max(0, 100 - len(errors) * 20 - len(warnings) * 6)
    return {
        "email_kind": kind,
        "byte_size": byte_size,
        "clipped_risk": byte_size > HTML_CLIP_LIMIT_BYTES,
        "image_count": scanner.img_count,
        "link_count": scanner.link_count,
        "has_dark_mode_meta": scanner.has_dark_meta,
        "has_unsubscribe": scanner.has_unsubscribe,
        "compatibility_score": score,
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


def audit_spf_record(record: str) -> dict[str, Any]:
    """Validate an SPF v=spf1 DNS TXT record string offline."""
    text = str(record or "").strip()
    if not text:
        raise ValueError("SPF record must be non-empty")

    tokens = text.split()
    errors: list[str] = []
    warnings: list[str] = []

    if tokens[0].lower() != "v=spf1":
        errors.append("SPF record must start with 'v=spf1'")

    lookup_count = 0
    all_mechanisms: list[str] = []
    for tok in tokens[1:]:
        low = tok.lower()
        base = low.lstrip("+-~?")
        if base == "all":
            all_mechanisms.append(low)
            if low == "+all" or low == "all":
                errors.append("overly permissive '+all' allows any server to spoof mail")
            elif low == "?all":
                warnings.append("neutral '?all' provides weak spoofing protection; prefer '~all' or '-all'")
        elif base.startswith("ptr"):
            warnings.append("deprecated 'ptr' mechanism should be removed")
            lookup_count += 1
        elif base.startswith("include:") or base == "a" or base.startswith("a:") or base == "mx" or base.startswith("mx:") or base.startswith("exists:") or base.startswith("redirect="):
            lookup_count += 1

    if not all_mechanisms:
        warnings.append("missing explicit 'all' terminator mechanism (recommend '-all' or '~all')")
    elif len(all_mechanisms) > 1:
        errors.append("multiple 'all' mechanisms present in SPF record")
    if lookup_count > 10:
        errors.append(f"DNS lookup count ({lookup_count}) exceeds RFC 7208 limit of 10")
    elif lookup_count >= 8:
        warnings.append(f"DNS lookup count ({lookup_count}/10) is close to the RFC 7208 ceiling")

    return {
        "valid": len(errors) == 0,
        "lookup_count": lookup_count,
        "lookup_limit": 10,
        "all_policy": all_mechanisms[-1] if all_mechanisms else None,
        "errors": errors,
        "warnings": warnings,
    }


def audit_dmarc_record(record: str) -> dict[str, Any]:
    """Validate a DMARC v=DMARC1 DNS TXT record string offline."""
    text = str(record or "").strip()
    if not text:
        raise ValueError("DMARC record must be non-empty")

    tags: dict[str, str] = {}
    for part in text.split(";"):
        piece = part.strip()
        if not piece or "=" not in piece:
            continue
        k, v = piece.split("=", 1)
        tags[k.strip().lower()] = v.strip()

    errors: list[str] = []
    warnings: list[str] = []

    if tags.get("v", "").upper() != "DMARC1":
        errors.append("DMARC record must start with 'v=DMARC1'")

    policy = tags.get("p", "").lower()
    if policy not in {"none", "quarantine", "reject"}:
        errors.append(f"invalid or missing DMARC policy 'p={policy}'; expected none, quarantine, or reject")
    elif policy == "none":
        warnings.append("policy 'p=none' is monitor-only; plan graduation to quarantine or reject")

    pct_raw = tags.get("pct", "100")
    try:
        pct = int(pct_raw)
        if not (0 <= pct <= 100):
            errors.append(f"invalid pct={pct}; must be 0..100")
        elif pct < 100:
            warnings.append(f"partial enforcement pct={pct}%; consider ramping to 100%")
    except ValueError:
        errors.append(f"non-integer pct value: {pct_raw!r}")
        pct = -1

    rua = tags.get("rua", "")
    if not rua:
        warnings.append("missing 'rua' aggregate report URI (e.g. mailto:dmarc@example.test)")
    elif "mailto:" not in rua.lower():
        errors.append("'rua' must specify a mailto: URI")

    adkim = tags.get("adkim", "r").lower()
    aspf = tags.get("aspf", "r").lower()
    if adkim not in {"r", "s"}:
        errors.append(f"invalid adkim={adkim!r}; expected 'r' or 's'")
    if aspf not in {"r", "s"}:
        errors.append(f"invalid aspf={aspf!r}; expected 'r' or 's'")

    return {
        "valid": len(errors) == 0,
        "policy": policy or None,
        "pct": pct,
        "adkim": adkim,
        "aspf": aspf,
        "has_rua": bool(rua),
        "errors": errors,
        "warnings": warnings,
    }


def score_spam_risk(
    subject: str,
    body_text: str,
    has_plain_text_part: bool = True,
    link_count: int | None = None,
) -> dict[str, Any]:
    """Score subject and body text for spam-trigger deliverability risks."""
    subj = str(subject or "").strip()
    body = str(body_text or "").strip()
    if not subj:
        raise ValueError("subject must be non-empty")

    combined = f"{subj}\n{body}".lower()
    matched_phrases = [phrase for phrase in SPAM_PHRASES if phrase in combined]

    letters = [ch for ch in subj if ch.isalpha()]
    upper_ratio = (sum(1 for ch in letters if ch.isupper()) / len(letters)) if letters else 0.0
    excl_count = subj.count("!") + body.count("!")
    inferred_links = link_count if link_count is not None else len(re.findall(r"https?://\S+", body))
    word_count = max(1, len(body.split()))
    links_per_100w = round(inferred_links / word_count * 100.0, 2)

    risk = 0.0
    signals: list[str] = []

    if matched_phrases:
        pts = min(40.0, len(matched_phrases) * 12.0)
        risk += pts
        signals.append(f"spam trigger phrases matched: {', '.join(matched_phrases)}")
    if upper_ratio >= 0.6 and len(letters) >= 6:
        risk += 20.0
        signals.append(f"subject ALL-CAPS ratio too high ({upper_ratio * 100:.0f}%)")
    if excl_count >= 3:
        risk += min(20.0, excl_count * 4.0)
        signals.append(f"excessive exclamation marks ({excl_count})")
    if not has_plain_text_part:
        risk += 15.0
        signals.append("missing text/plain multipart alternative")
    if inferred_links >= 4 and links_per_100w >= 8.0:
        risk += 15.0
        signals.append(f"high link density ({inferred_links} links, {links_per_100w}/100w)")
    if len(subj) > 78:
        risk += 8.0
        signals.append(f"subject length ({len(subj)} chars) risks mobile truncation")

    risk_score = round(min(100.0, risk), 1)
    tier = "high_risk" if risk_score >= 55 else ("moderate" if risk_score >= 25 else "low_risk")

    return {
        "risk_score": risk_score,
        "deliverability_score": round(100.0 - risk_score, 1),
        "risk_tier": tier,
        "matched_phrases": matched_phrases,
        "subject_upper_ratio": round(upper_ratio, 3),
        "exclamation_count": excl_count,
        "link_count": inferred_links,
        "signals": signals or ["clean copy with low deliverability risk"],
    }


TOOL_HANDLERS = {
    "lint_email_html": lint_email_html,
    "audit_spf_record": audit_spf_record,
    "audit_dmarc_record": audit_dmarc_record,
    "score_spam_risk": score_spam_risk,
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
    parser = argparse.ArgumentParser(description="Email HTML, SPF/DKIM & Deliverability Linter CLI")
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
