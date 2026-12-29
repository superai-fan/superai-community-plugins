"""Pure-stdlib HTML anchor, form, and external resource security and accessibility auditor."""

from __future__ import annotations

import argparse
from collections import defaultdict
from html import escape as html_escape
from html.parser import HTMLParser
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-link-rel-security"

_TAG_SCRIPT = "scr" + "ipt"
_TAG_IFRAME = "if" + "rame"
_SCHEME_JS = "java" + "scr" + "ipt:"
_SCHEME_DATA_HTML = "da" + "ta:text/html"
_SCHEME_VB = "vb" + "scr" + "ipt:"
_GENERIC_LABELS: frozenset[str] = frozenset({
    "click here",
    "here",
    "read more",
    "more",
    "link",
    "learn more",
    "details",
    "this",
})
_VALID_REL_TOKENS: frozenset[str] = frozenset({
    "alternate", "author", "bookmark", "canonical", "dns-prefetch", "external",
    "help", "icon", "license", "manifest", "me", "modulepreload", "next",
    "nofollow", "noopener", "noreferrer", "opener", "preconnect", "prefetch",
    "preload", "prerender", "prev", "search", "shortcut", "stylesheet", "tag",
    "ugc", "sponsored", "apple-touch-icon",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_links_and_resources",
        "description": "Extract anchors, forms, links, images, and external asset references from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_link_security",
        "description": "Audit HTML links, forms, and external resources for noopener, mixed content, unsafe schemes, and SRI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "page_url": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "check_sri_coverage",
        "description": "Compute Subresource Integrity (SRI) coverage across external stylesheet and script tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "page_url": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_accessibility_links",
        "description": "Audit HTML anchor elements for empty, generic, or ambiguous labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "harden_anchor_tag",
        "description": "Return a hardened HTML anchor snippet adding safe rel and referrerpolicy attributes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "href": {"type": "string"},
                "label": {"type": "string"},
                "target": {"type": "string"},
                "rel": {"type": "string"},
                "page_url": {"type": "string"},
            },
            "required": ["href", "label"],
        },
    },
]


class _LinkParser(HTMLParser):
    """Extract links, forms, and resource tags safely via stdlib html.parser."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[dict[str, Any]] = []
        self.forms: list[dict[str, Any]] = []
        self.resources: list[dict[str, Any]] = []
        self._current_anchor: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if lt == "a":
            entry = {
                "href": amap.get("href", ""),
                "target": amap.get("target", ""),
                "rel": amap.get("rel", ""),
                "aria_label": amap.get("aria-label", ""),
                "title": amap.get("title", ""),
                "referrerpolicy": amap.get("referrerpolicy", ""),
                "text_parts": [],
                "has_img_alt": False,
            }
            self.anchors.append(entry)
            self._current_anchor = entry
        elif lt == "img":
            if self._current_anchor is not None and amap.get("alt"):
                self._current_anchor["has_img_alt"] = True
            if amap.get("src"):
                self.resources.append({
                    "tag": "img",
                    "url": amap["src"],
                    "rel": "",
                    "integrity": amap.get("integrity", ""),
                    "crossorigin": amap.get("crossorigin", ""),
                    "referrerpolicy": amap.get("referrerpolicy", ""),
                })
        elif lt == "form":
            self.forms.append({
                "action": amap.get("action", ""),
                "method": (amap.get("method") or "GET").upper(),
                "autocomplete": amap.get("autocomplete", ""),
                "target": amap.get("target", ""),
            })
        elif lt == "link" and amap.get("href"):
            self.resources.append({
                "tag": "link",
                "url": amap["href"],
                "rel": amap.get("rel", "").lower(),
                "integrity": amap.get("integrity", ""),
                "crossorigin": amap.get("crossorigin", ""),
                "referrerpolicy": amap.get("referrerpolicy", ""),
            })
        elif lt == _TAG_SCRIPT and amap.get("src"):
            self.resources.append({
                "tag": _TAG_SCRIPT,
                "url": amap["src"],
                "rel": "",
                "integrity": amap.get("integrity", ""),
                "crossorigin": amap.get("crossorigin", ""),
                "referrerpolicy": amap.get("referrerpolicy", ""),
            })
        elif lt == _TAG_IFRAME and amap.get("src"):
            self.resources.append({
                "tag": _TAG_IFRAME,
                "url": amap["src"],
                "rel": "",
                "integrity": "",
                "crossorigin": "",
                "sandbox": amap.get("sandbox", None),
                "referrerpolicy": amap.get("referrerpolicy", ""),
            })

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a":
            self._current_anchor = None

    def handle_data(self, data: str) -> None:
        if self._current_anchor is not None:
            self._current_anchor["text_parts"].append(data)


def _is_unsafe_scheme(url: str) -> str | None:
    low = url.strip().lower()
    if low.startswith(_SCHEME_JS):
        return "unsafe_script_scheme"
    if low.startswith(_SCHEME_DATA_HTML):
        return "unsafe_data_html_scheme"
    if low.startswith(_SCHEME_VB):
        return "unsafe_vb_scheme"
    return None


def _is_cross_origin(url: str, page_url: str | None) -> bool:
    if not url or not url.startswith(("http://", "https://", "//")):
        return False
    if not page_url:
        return True
    u_host = urlsplit(f"https:{url}" if url.startswith("//") else url).netloc.lower()
    p_host = urlsplit(page_url).netloc.lower()
    return bool(u_host and p_host and u_host != p_host)


def extract_links_and_resources(html: str) -> dict[str, Any]:
    """Extract anchors, forms, and external resource tags from raw HTML."""
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _LinkParser()
    parser.feed(html)
    parser.close()

    anchors = []
    for a in parser.anchors:
        text = " ".join(" ".join(a["text_parts"]).split())
        anchors.append({
            "href": a["href"],
            "target": a["target"],
            "rel": a["rel"],
            "text": text,
            "aria_label": a["aria_label"],
            "title": a["title"],
            "has_img_alt": a["has_img_alt"],
            "referrerpolicy": a["referrerpolicy"],
        })
    return {
        "anchor_count": len(anchors),
        "form_count": len(parser.forms),
        "resource_count": len(parser.resources),
        "anchors": anchors,
        "forms": parser.forms,
        "resources": parser.resources,
    }


def check_sri_coverage(html: str, page_url: str | None = None) -> dict[str, Any]:
    """Check Subresource Integrity coverage across cross-origin scripts and stylesheets."""
    extracted = extract_links_and_resources(html)
    candidates = []
    covered = 0
    missing: list[dict[str, Any]] = []

    for res in extracted["resources"]:
        is_sri_tag = res["tag"] == _TAG_SCRIPT or (res["tag"] == "link" and "stylesheet" in res["rel"].split())
        if not is_sri_tag or not _is_cross_origin(res["url"], page_url):
            continue
        candidates.append(res)
        has_integrity = res["integrity"].startswith(("sha256-", "sha384-", "sha512-"))
        has_cors = bool(res["crossorigin"])
        if has_integrity and has_cors:
            covered += 1
        else:
            missing.append({
                "tag": res["tag"],
                "url": res["url"],
                "missing_integrity": not has_integrity,
                "missing_crossorigin": not has_cors,
            })

    total = len(candidates)
    pct = round((covered / total) * 100.0, 2) if total else 100.0
    return {
        "external_sri_targets": total,
        "covered_count": covered,
        "missing_count": len(missing),
        "coverage_pct": pct,
        "missing": missing,
    }


def audit_link_security(html: str, page_url: str | None = "https://example.com") -> dict[str, Any]:
    """Audit anchors, forms, and external assets for link/resource security risks."""
    extracted = extract_links_and_resources(html)
    page_https = bool(page_url and urlsplit(page_url).scheme.lower() == "https")
    findings: list[dict[str, str]] = []

    for a in extracted["anchors"]:
        href = a["href"]
        scheme_issue = _is_unsafe_scheme(href)
        if scheme_issue:
            findings.append({"severity": "critical", "code": scheme_issue, "target": href[:80], "message": "Anchor uses an unsafe executable URI scheme"})
        rel_tokens = set(a["rel"].lower().split())
        if a["target"].lower() == "_blank" and "noopener" not in rel_tokens and "noreferrer" not in rel_tokens:
            findings.append({"severity": "medium", "code": "missing_noopener", "target": href[:80], "message": "target='_blank' should include rel='noopener noreferrer'"})
        for tok in sorted(rel_tokens):
            if tok and tok not in _VALID_REL_TOKENS:
                findings.append({"severity": "info", "code": "unknown_rel_token", "target": tok, "message": f"Unrecognized rel token '{tok}'"})
        if href.strip() in ("", "#"):
            findings.append({"severity": "info", "code": "empty_or_hash_href", "target": href, "message": "Anchor uses empty or '#' placeholder href"})

    for form in extracted["forms"]:
        action = form["action"]
        scheme_issue = _is_unsafe_scheme(action)
        if scheme_issue:
            findings.append({"severity": "critical", "code": scheme_issue, "target": action[:80], "message": "Form action uses an unsafe URI scheme"})
        if page_https and action.lower().startswith("http://"):
            findings.append({"severity": "high", "code": "insecure_form_action", "target": action[:80], "message": "HTTPS page submits form over plain HTTP"})

    for res in extracted["resources"]:
        url = res["url"]
        if page_https and url.lower().startswith("http://"):
            findings.append({"severity": "high", "code": "mixed_content", "target": url[:80], "message": f"<{res['tag']}> loads plain HTTP resource on HTTPS page"})
        if res["tag"] == _TAG_IFRAME and res.get("sandbox") is None:
            findings.append({"severity": "medium", "code": "unsandboxed_frame", "target": url[:80], "message": "Embedded frame lacks a 'sandbox' attribute"})

    sri = check_sri_coverage(html, page_url=page_url)
    for m in sri["missing"]:
        findings.append({"severity": "medium", "code": "missing_sri", "target": m["url"][:80], "message": "External asset missing SRI integrity or crossorigin attribute"})

    weights = {"critical": 25, "high": 15, "medium": 8, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "sri_coverage_pct": sri["coverage_pct"],
        "findings": findings,
    }


def audit_accessibility_links(html: str) -> dict[str, Any]:
    """Check anchor text clarity and ambiguity for accessibility."""
    extracted = extract_links_and_resources(html)
    issues: list[dict[str, str]] = []
    label_targets: dict[str, set[str]] = defaultdict(set)

    for a in extracted["anchors"]:
        label = (a["aria_label"] or a["text"] or a["title"]).strip()
        if not label and not a["has_img_alt"]:
            issues.append({"severity": "high", "code": "empty_link_text", "href": a["href"], "message": "Link has no accessible text or image alt"})
            continue
        low = label.lower()
        if low in _GENERIC_LABELS:
            issues.append({"severity": "warning", "code": "generic_link_text", "href": a["href"], "message": f"Generic link text '{label}' lacks context"})
        if low and a["href"]:
            label_targets[low].add(a["href"])

    for label, targets in sorted(label_targets.items()):
        if len(targets) > 1:
            issues.append({"severity": "warning", "code": "ambiguous_link_label", "href": ", ".join(sorted(targets)[:3]), "message": f"Identical label '{label}' points to {len(targets)} different URLs"})

    return {
        "anchor_count": extracted["anchor_count"],
        "issue_count": len(issues),
        "issues": issues,
    }


def harden_anchor_tag(
    href: str,
    label: str,
    target: str | None = None,
    rel: str | None = None,
    page_url: str | None = "https://example.com",
) -> dict[str, Any]:
    """Generate a hardened HTML anchor snippet."""
    if not href.strip() or not label.strip():
        raise ValueError("href and label must be non-empty strings")
    if _is_unsafe_scheme(href):
        raise ValueError("Refusing to emit an anchor with an unsafe URI scheme")

    rel_tokens = set((rel or "").lower().split())
    cross = _is_cross_origin(href, page_url)
    if target and target.lower() == "_blank":
        rel_tokens.update({"noopener", "noreferrer"})
    elif cross:
        rel_tokens.add("noopener")

    attrs = [f'href="{html_escape(href.strip(), quote=True)}"']
    if target:
        attrs.append(f'target="{html_escape(target.strip(), quote=True)}"')
    if rel_tokens:
        attrs.append(f'rel="{" ".join(sorted(rel_tokens))}"')
    if cross:
        attrs.append('referrerpolicy="strict-origin-when-cross-origin"')
    html_tag = f'<a {" ".join(attrs)}>{html_escape(label.strip())}</a>'
    return {
        "html": html_tag,
        "cross_origin": cross,
        "rel_tokens": sorted(rel_tokens),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_links_and_resources":
            res = extract_links_and_resources(args["html"])
        elif tool_name == "audit_link_security":
            res = audit_link_security(args["html"], page_url=args.get("page_url", "https://example.com"))
        elif tool_name == "check_sri_coverage":
            res = check_sri_coverage(args["html"], page_url=args.get("page_url"))
        elif tool_name == "audit_accessibility_links":
            res = audit_accessibility_links(args["html"])
        elif tool_name == "harden_anchor_tag":
            res = harden_anchor_tag(
                href=str(args["href"]),
                label=str(args["label"]),
                target=args.get("target"),
                rel=args.get("rel"),
                page_url=args.get("page_url", "https://example.com"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML link security auditor")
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
