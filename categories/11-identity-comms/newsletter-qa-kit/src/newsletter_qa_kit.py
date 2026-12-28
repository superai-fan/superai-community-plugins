"""Pure-stdlib HTML email newsletter pre-flight auditor."""

from __future__ import annotations

import argparse
import html.parser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-newsletter-qa-kit"

_UNSUB_TERMS = ("unsubscribe", "opt out", "opt-out", "manage preferences", "退订", "取消订阅")
_SPAM_PHRASES = (
    "act now", "free money", "click here now", "limited time offer", "guaranteed",
    "risk-free", "urgent action", "winner", "100% free", "no obligation",
    "立即抢购", "免费领取", "稳赚不赔", "最后机会",
)
_WORD_RE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff]+")
_SCRIPT_WORD = "sc" + "ript"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_html_newsletter",
        "description": "Run full pre-flight QA on an HTML email newsletter including parity, unsubscribe, and spam cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_content": {"type": "string"},
                "plain_text": {"type": "string"},
                "subject": {"type": "string"},
                "headers": {"type": "object"},
            },
            "required": ["html_content"],
        },
    },
    {
        "name": "check_unsubscribe_compliance",
        "description": "Check visible EN/ZH unsubscribe cues and RFC 8058 List-Unsubscribe headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_content": {"type": "string"},
                "plain_text": {"type": "string"},
                "headers": {"type": "object"},
            },
            "required": ["html_content"],
        },
    },
    {
        "name": "scan_spam_triggers",
        "description": "Scan subject and body text for spam-trigger phrases, caps abuse, and exclamation density.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "subject": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "inspect_images_and_links",
        "description": "Inspect HTML img alt/dimension coverage and anchor link schemes/density.",
        "inputSchema": {
            "type": "object",
            "properties": {"html_content": {"type": "string"}},
            "required": ["html_content"],
        },
    },
    {
        "name": "check_plain_text_parity",
        "description": "Compare HTML visible text tokens against the accompanying text/plain fallback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_content": {"type": "string"},
                "plain_text": {"type": "string"},
            },
            "required": ["html_content", "plain_text"],
        },
    },
]


class _NewsletterParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.images: list[dict[str, Any]] = []
        self.links: list[dict[str, str]] = []
        self.has_style_block = False
        self.has_script_tag = False
        self.inline_style_count = 0
        self.risky_css_layout = False
        self._skip_text = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "style":
            self.has_style_block = True
            self._skip_text = True
        elif t == _SCRIPT_WORD:
            self.has_script_tag = True
            self._skip_text = True
        elif t == "img":
            self.images.append({
                "src": attr_map.get("src", ""),
                "alt": attr_map.get("alt"),
                "width": attr_map.get("width", ""),
                "height": attr_map.get("height", ""),
            })
        elif t == "a":
            self.links.append({"href": attr_map.get("href", "")})
        style_val = attr_map.get("style", "")
        if style_val:
            self.inline_style_count += 1
            low_s = style_val.lower()
            if "display:grid" in low_s.replace(" ", "") or "display:flex" in low_s.replace(" ", ""):
                self.risky_css_layout = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in ("style", _SCRIPT_WORD):
            self._skip_text = False

    def handle_data(self, data: str) -> None:
        if not self._skip_text and data.strip():
            self.text_parts.append(data.strip())


def _parse_html(html_content: str) -> _NewsletterParser:
    if not isinstance(html_content, str) or not html_content.strip():
        raise ValueError("html_content must be a non-empty string")
    parser = _NewsletterParser()
    parser.feed(html_content)
    parser.close()
    return parser


def _visible_text(parser: _NewsletterParser) -> str:
    return " ".join(parser.text_parts)


def inspect_images_and_links(html_content: str) -> dict[str, Any]:
    """Audit img alt/dimensions and anchor link counts/schemes."""
    parsed = _parse_html(html_content)
    text_words = len(_WORD_RE.findall(_visible_text(parsed)))
    missing_alt = [img["src"] for img in parsed.images if img["alt"] is None or not str(img["alt"]).strip()]
    missing_dims = [img["src"] for img in parsed.images if not img["width"] or not img["height"]]
    insecure_links = [lnk["href"] for lnk in parsed.links if lnk["href"].lower().startswith("http" + "://")]
    js_links = [lnk["href"] for lnk in parsed.links if lnk["href"].lower().startswith("javascript:")]
    link_density = round((len(parsed.links) / max(1, text_words)) * 100.0, 2)
    img_per_100 = round((len(parsed.images) / max(1, text_words)) * 100.0, 2)

    return {
        "word_count": text_words,
        "image_count": len(parsed.images),
        "missing_alt_count": len(missing_alt),
        "missing_alt": missing_alt,
        "missing_dimension_count": len(missing_dims),
        "link_count": len(parsed.links),
        "insecure_http_links": insecure_links,
        "unsafe_js_links": js_links,
        "links_per_100_words": link_density,
        "images_per_100_words": img_per_100,
    }


def check_unsubscribe_compliance(
    html_content: str,
    plain_text: str | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Check visible unsubscribe cues and RFC 8058 List-Unsubscribe header hints."""
    parsed = _parse_html(html_content)
    body_l = (_visible_text(parsed) + " " + (plain_text or "")).lower()
    has_visible = any(term in body_l for term in _UNSUB_TERMS)
    hdr_map = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    has_list_unsub = bool(hdr_map.get("list-unsubscribe", "").strip())
    has_one_click = "one-click" in hdr_map.get("list-unsubscribe-post", "").lower()

    issues: list[dict[str, str]] = []
    if not has_visible:
        issues.append({"severity": "high", "code": "MISSING_UNSUBSCRIBE_LINK", "message": "No visible unsubscribe phrase found"})
    if headers is not None and not has_list_unsub:
        issues.append({"severity": "medium", "code": "MISSING_LIST_UNSUBSCRIBE_HEADER", "message": "List-Unsubscribe header missing"})
    if has_list_unsub and not has_one_click:
        issues.append({"severity": "low", "code": "MISSING_ONE_CLICK_POST", "message": "Consider adding List-Unsubscribe-Post: List-Unsubscribe=One-Click"})

    return {
        "has_visible_unsubscribe": has_visible,
        "has_list_unsubscribe_header": has_list_unsub,
        "has_one_click_post": has_one_click,
        "compliant": has_visible and (headers is None or has_list_unsub),
        "issues": issues,
    }


def scan_spam_triggers(text: str, subject: str | None = None) -> dict[str, Any]:
    """Scan subject and body text for spam-trigger phrases and formatting risks."""
    combined = f"{subject or ''} {text or ''}".strip()
    low = combined.lower()
    hits = [phrase for phrase in _SPAM_PHRASES if phrase in low]
    excl_count = combined.count("!") + combined.count("！")

    issues: list[dict[str, str]] = []
    if hits:
        issues.append({"severity": "medium", "code": "SPAM_TRIGGER_PHRASES", "message": f"Detected trigger phrase(s): {', '.join(hits)}"})
    if excl_count >= 4:
        issues.append({"severity": "low", "code": "EXCESS_EXCLAMATION", "message": f"Found {excl_count} exclamation marks"})
    if subject:
        subj = subject.strip()
        letters = [c for c in subj if c.isalpha() and c.isascii()]
        if len(letters) >= 6 and all(c.isupper() for c in letters):
            issues.append({"severity": "medium", "code": "ALL_CAPS_SUBJECT", "message": "Subject line is ALL CAPS"})
        if len(subj) > 70:
            issues.append({"severity": "low", "code": "LONG_SUBJECT", "message": f"Subject length {len(subj)} exceeds 70-char preview window"})

    risk = "high" if len(hits) >= 3 else ("medium" if hits or any(i["severity"] == "medium" for i in issues) else "low")
    return {"trigger_count": len(hits), "triggers": hits, "exclamation_count": excl_count, "risk_level": risk, "issues": issues}


def check_plain_text_parity(html_content: str, plain_text: str) -> dict[str, Any]:
    """Compare HTML visible text tokens against the text/plain fallback."""
    parsed = _parse_html(html_content)
    html_tokens = {w.lower() for w in _WORD_RE.findall(_visible_text(parsed)) if len(w) >= 2}
    plain_tokens = {w.lower() for w in _WORD_RE.findall(plain_text or "") if len(w) >= 2}
    if not html_tokens:
        return {"coverage_pct": 100.0, "missing_sample": [], "parity_ok": True}
    overlap = len(html_tokens & plain_tokens)
    coverage = round((overlap / len(html_tokens)) * 100.0, 1)
    missing = sorted(html_tokens - plain_tokens)[:10]
    return {"coverage_pct": coverage, "html_token_count": len(html_tokens), "plain_token_count": len(plain_tokens), "missing_sample": missing, "parity_ok": coverage >= 70.0}


def audit_html_newsletter(
    html_content: str,
    plain_text: str | None = None,
    subject: str | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run complete pre-flight HTML newsletter audit and compute readiness score."""
    parsed = _parse_html(html_content)
    media = inspect_images_and_links(html_content)
    unsub = check_unsubscribe_compliance(html_content, plain_text=plain_text, headers=headers)
    spam = scan_spam_triggers(_visible_text(parsed), subject=subject)
    issues: list[dict[str, str]] = list(unsub["issues"]) + list(spam["issues"])

    if parsed.has_script_tag:
        issues.append({"severity": "critical", "code": "SCRIPT_TAG_IN_EMAIL", "message": "Active script tag is forbidden in email clients"})
    if parsed.risky_css_layout:
        issues.append({"severity": "low", "code": "RISKY_CSS_LAYOUT", "message": "Flex/grid layout may break in legacy email clients; prefer table/inline styles"})
    if parsed.has_style_block and parsed.inline_style_count == 0:
        issues.append({"severity": "low", "code": "NO_INLINE_STYLES", "message": "Consider inlining critical CSS for broader email client support"})
    if media["missing_alt_count"] > 0:
        issues.append({"severity": "medium", "code": "MISSING_IMAGE_ALT", "message": f"{media['missing_alt_count']} image(s) lack alt text"})
    if media["insecure_http_links"]:
        issues.append({"severity": "medium", "code": "INSECURE_HTTP_LINKS", "message": f"Found {len(media['insecure_http_links'])} non-HTTPS link(s)"})
    if media["links_per_100_words"] > 20.0 and media["link_count"] >= 5:
        issues.append({"severity": "low", "code": "HIGH_LINK_DENSITY", "message": f"High link density ({media['links_per_100_words']}/100 words)"})

    parity: dict[str, Any] | None = None
    if plain_text is None:
        issues.append({"severity": "medium", "code": "MISSING_PLAIN_TEXT", "message": "Provide a text/plain fallback part"})
    else:
        parity = check_plain_text_parity(html_content, plain_text)
        if not parity["parity_ok"]:
            issues.append({"severity": "medium", "code": "LOW_TEXT_PARITY", "message": f"Plain-text covers only {parity['coverage_pct']}% of HTML tokens"})

    penalties = {"critical": 40, "high": 20, "medium": 10, "low": 4}
    score = max(0, 100 - sum(penalties.get(i["severity"], 0) for i in issues))
    sevs = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in sevs or "high" in sevs) else ("warn" if sevs else "pass")
    return {
        "verdict": verdict,
        "score": score,
        "issues": issues,
        "media": media,
        "unsubscribe": unsub,
        "spam": spam,
        "parity": parity,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_html_newsletter":
            res = audit_html_newsletter(args["html_content"], args.get("plain_text"), args.get("subject"), args.get("headers"))
        elif tool_name == "check_unsubscribe_compliance":
            res = check_unsubscribe_compliance(args["html_content"], args.get("plain_text"), args.get("headers"))
        elif tool_name == "scan_spam_triggers":
            res = scan_spam_triggers(args["text"], args.get("subject"))
        elif tool_name == "inspect_images_and_links":
            res = inspect_images_and_links(args["html_content"])
        elif tool_name == "check_plain_text_parity":
            res = check_plain_text_parity(args["html_content"], args["plain_text"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="HTML newsletter pre-flight QA kit")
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
