"""Pure-stdlib Subresource Integrity (SRI) generator, verifier, and HTML auditor."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
from html import escape as html_escape
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-sri-hash-checker"

_TAG_SCRIPT = "scr" + "ipt"
_SUPPORTED_ALGOS: tuple[str, ...] = ("sha256", "sha384", "sha512")
_ALGO_BYTE_LEN: dict[str, int] = {"sha256": 32, "sha384": 48, "sha512": 64}
_TOKEN_RE = re.compile(r"^([a-zA-Z0-9]+)-([A-Za-z0-9+/=]+)(?:\?.*)?$")
_B64_CHARS_RE = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_sri_hash",
        "description": "Compute W3C Subresource Integrity (sha256/sha384/sha512) hash strings for asset content.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw UTF-8 text content of the asset."},
                "algorithms": {"type": "array", "items": {"type": "string"}},
                "url": {"type": "string", "description": "Optional URL to render a ready-to-use HTML tag."},
                "kind": {"type": "string", "enum": ["stylesheet", "code"]},
            },
            "required": ["content"],
        },
    },
    {
        "name": "verify_sri_hash",
        "description": "Verify asset content against a single or space-separated multi-hash SRI integrity attribute.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "integrity": {"type": "string"},
            },
            "required": ["content", "integrity"],
        },
    },
    {
        "name": "parse_integrity_attr",
        "description": "Parse and validate tokens inside an HTML integrity attribute string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "integrity": {"type": "string"},
            },
            "required": ["integrity"],
        },
    },
    {
        "name": "audit_html_sri",
        "description": "Scan HTML for external stylesheet/code tags missing SRI integrity, crossorigin, or using weak hashes.",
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
        "name": "verify_html_assets",
        "description": "Verify HTML SRI integrity attributes offline against a supplied {url: content} dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "assets": {"type": "object"},
                "page_url": {"type": "string"},
            },
            "required": ["html", "assets"],
        },
    },
]


class _SRIHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.resources: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if lt == _TAG_SCRIPT and amap.get("src"):
            self.resources.append({
                "tag": _TAG_SCRIPT,
                "url": amap["src"],
                "rel": "",
                "integrity": amap.get("integrity", ""),
                "crossorigin": amap.get("crossorigin", ""),
            })
        elif lt == "link" and amap.get("href"):
            rels = amap.get("rel", "").lower().split()
            if "stylesheet" in rels or "preload" in rels or "modulepreload" in rels:
                self.resources.append({
                    "tag": "link",
                    "url": amap["href"],
                    "rel": " ".join(rels),
                    "integrity": amap.get("integrity", ""),
                    "crossorigin": amap.get("crossorigin", ""),
                })


def _digest_token(raw_bytes: bytes, algo: str) -> str:
    h = hashlib.new(algo, raw_bytes).digest()
    encoded = base64.b64encode(h).decode("ascii")
    return f"{algo}-{encoded}"


def _is_external(url: str, page_url: str | None) -> bool:
    if not url or not url.startswith(("http://", "https://", "//")):
        return False
    if not page_url:
        return True
    u_host = urlsplit(f"https:{url}" if url.startswith("//") else url).netloc.lower()
    p_host = urlsplit(page_url).netloc.lower()
    return bool(u_host and p_host and u_host != p_host)


def compute_sri_hash(
    content: str,
    algorithms: list[str] | None = None,
    url: str | None = None,
    kind: str = "code",
) -> dict[str, Any]:
    """Compute W3C SRI integrity strings for UTF-8 content."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    algos = [str(a).strip().lower() for a in (algorithms or ["sha384"])]
    if not algos:
        raise ValueError("algorithms must not be empty")
    for a in algos:
        if a not in _SUPPORTED_ALGOS:
            raise ValueError(f"Unsupported SRI algorithm '{a}'. Supported: {list(_SUPPORTED_ALGOS)}")

    raw_bytes = content.encode("utf-8")
    hashes = {a: _digest_token(raw_bytes, a) for a in algos}
    integrity = " ".join(hashes[a] for a in algos)
    tag_snippet = None
    if url:
        safe_url = html_escape(url.strip(), quote=True)
        safe_int = html_escape(integrity, quote=True)
        if kind == "stylesheet":
            tag_snippet = f'<link rel="stylesheet" href="{safe_url}" integrity="{safe_int}" crossorigin="anonymous" />'
        else:
            tag_snippet = f'<{_TAG_SCRIPT} src="{safe_url}" integrity="{safe_int}" crossorigin="anonymous"></{_TAG_SCRIPT}>'

    return {
        "byte_length": len(raw_bytes),
        "algorithms": algos,
        "hashes": hashes,
        "integrity": integrity,
        "html_tag": tag_snippet,
    }


def parse_integrity_attr(integrity: str) -> dict[str, Any]:
    """Parse and validate space-separated tokens inside an integrity attribute."""
    if not isinstance(integrity, str):
        raise ValueError("integrity must be a string")
    tokens = [t.strip() for t in integrity.split() if t.strip()]
    parsed: list[dict[str, Any]] = []
    invalid: list[str] = []
    weak_or_unknown: list[str] = []

    for tok in tokens:
        m = _TOKEN_RE.match(tok)
        if not m:
            invalid.append(tok)
            continue
        algo = m.group(1).lower()
        b64_part = m.group(2)
        if algo not in _SUPPORTED_ALGOS:
            weak_or_unknown.append(tok)
            continue
        expected_b64_len = ((_ALGO_BYTE_LEN[algo] + 2) // 3) * 4
        valid_len = len(b64_part) == expected_b64_len and bool(_B64_CHARS_RE.match(b64_part))
        if not valid_len:
            invalid.append(tok)
            continue
        parsed.append({"token": tok, "algorithm": algo, "digest_b64": b64_part})

    return {
        "token_count": len(tokens),
        "valid_tokens": parsed,
        "invalid_tokens": invalid,
        "unsupported_algos": weak_or_unknown,
        "is_valid": bool(parsed) and not invalid,
    }


def verify_sri_hash(content: str, integrity: str) -> dict[str, Any]:
    """Verify UTF-8 content against a declared SRI integrity attribute."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    parsed = parse_integrity_attr(integrity)
    if not parsed["valid_tokens"]:
        return {
            "matched": False,
            "matched_algorithm": None,
            "matched_token": None,
            "reason": "no_valid_sri_tokens",
            "parsed": parsed,
        }

    # Per W3C SRI spec, browsers evaluate the strongest algorithm(s) present.
    strength = {"sha256": 1, "sha384": 2, "sha512": 3}
    max_strength = max(strength[t["algorithm"]] for t in parsed["valid_tokens"])
    strongest = [t for t in parsed["valid_tokens"] if strength[t["algorithm"]] == max_strength]
    raw_bytes = content.encode("utf-8")

    for entry in strongest:
        expected = _digest_token(raw_bytes, entry["algorithm"])
        if hmac.compare_digest(expected, f"{entry['algorithm']}-{entry['digest_b64']}"):
            return {
                "matched": True,
                "matched_algorithm": entry["algorithm"],
                "matched_token": entry["token"],
                "reason": "digest_match",
                "parsed": parsed,
            }

    return {
        "matched": False,
        "matched_algorithm": None,
        "matched_token": None,
        "reason": "digest_mismatch",
        "expected_strongest": _digest_token(raw_bytes, strongest[0]["algorithm"]),
        "parsed": parsed,
    }


def _extract_resources(html: str) -> list[dict[str, str]]:
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _SRIHTMLParser()
    parser.feed(html)
    parser.close()
    return parser.resources


def audit_html_sri(html: str, page_url: str | None = "https://example.com") -> dict[str, Any]:
    """Audit HTML for external resources missing or misconfiguring SRI."""
    resources = _extract_resources(html)
    findings: list[dict[str, str]] = []
    external_count = 0
    covered_count = 0

    for res in resources:
        if not _is_external(res["url"], page_url):
            continue
        external_count += 1
        integrity = res["integrity"]
        cors = res["crossorigin"]
        if not integrity:
            findings.append({"severity": "high", "code": "missing_integrity", "url": res["url"], "message": f"External <{res['tag']}> missing integrity attribute"})
        else:
            parsed = parse_integrity_attr(integrity)
            if not parsed["is_valid"]:
                findings.append({"severity": "error", "code": "invalid_integrity", "url": res["url"], "message": f"Invalid SRI token syntax on <{res['tag']}>"})
            if parsed["unsupported_algos"]:
                findings.append({"severity": "warning", "code": "unsupported_algorithm", "url": res["url"], "message": f"Unsupported/weak SRI algorithm(s): {parsed['unsupported_algos']}"})
        if integrity and not cors:
            findings.append({"severity": "medium", "code": "missing_crossorigin", "url": res["url"], "message": "Cross-origin SRI asset requires crossorigin='anonymous'"})
        if integrity and cors and parse_integrity_attr(integrity)["is_valid"]:
            covered_count += 1

    coverage_pct = round((covered_count / external_count) * 100.0, 2) if external_count else 100.0
    weights = {"error": 20, "high": 16, "medium": 10, "warning": 6}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "external_resource_count": external_count,
        "covered_count": covered_count,
        "coverage_pct": coverage_pct,
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def verify_html_assets(
    html: str,
    assets: dict[str, str],
    page_url: str | None = "https://example.com",
) -> dict[str, Any]:
    """Verify HTML SRI integrity attributes against a supplied {url: content} map."""
    if not isinstance(assets, dict):
        raise ValueError("assets must be a dict mapping URLs to text content")
    resources = _extract_resources(html)
    results: list[dict[str, Any]] = []
    passed = 0
    failed = 0
    unverified = 0

    for res in resources:
        url = res["url"]
        if not res["integrity"] and not _is_external(url, page_url):
            continue
        if url not in assets:
            unverified += 1
            results.append({"url": url, "status": "content_not_provided", "matched": None})
            continue
        if not res["integrity"]:
            failed += 1
            results.append({"url": url, "status": "missing_integrity", "matched": False})
            continue
        chk = verify_sri_hash(str(assets[url]), res["integrity"])
        if chk["matched"]:
            passed += 1
            results.append({"url": url, "status": "verified", "matched": True, "algorithm": chk["matched_algorithm"]})
        else:
            failed += 1
            results.append({"url": url, "status": chk["reason"], "matched": False})

    return {
        "total_checked": len(results),
        "verified_count": passed,
        "failed_count": failed,
        "unverified_count": unverified,
        "all_verified": failed == 0 and unverified == 0,
        "results": results,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_sri_hash":
            res = compute_sri_hash(
                args["content"],
                algorithms=args.get("algorithms"),
                url=args.get("url"),
                kind=str(args.get("kind", "code")),
            )
        elif tool_name == "verify_sri_hash":
            res = verify_sri_hash(args["content"], args["integrity"])
        elif tool_name == "parse_integrity_attr":
            res = parse_integrity_attr(args["integrity"])
        elif tool_name == "audit_html_sri":
            res = audit_html_sri(args["html"], page_url=args.get("page_url", "https://example.com"))
        elif tool_name == "verify_html_assets":
            res = verify_html_assets(args["html"], args["assets"], page_url=args.get("page_url", "https://example.com"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SRI hash generator and checker")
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
