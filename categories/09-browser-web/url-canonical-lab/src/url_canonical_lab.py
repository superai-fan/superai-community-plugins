"""Pure-stdlib URL canonicalizer, tracking-parameter stripper, and hreflang validator."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import posixpath
import re
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

PLUGIN_ID = "superai-url-canonical-lab"

_DEFAULT_PORTS: dict[str, int] = {"http": 80, "https": 443}
_TRACKING_PREFIXES: tuple[str, ...] = ("utm_", "ga_", "pk_", "mtm_", "hsa_")
_TRACKING_EXACT: frozenset[str] = frozenset({
    "fbclid",
    "gclid",
    "gclsrc",
    "dclid",
    "msclkid",
    "twclid",
    "ttclid",
    "yclid",
    "igshid",
    "mc_cid",
    "mc_eid",
    "mkt_tok",
    "_hsenc",
    "_hsmi",
    "spm",
    "ref",
    "ref_src",
    "si",
})
_UNRESERVED_RE = re.compile(r"^[A-Za-z0-9\-._~]$")
_PCT_RE = re.compile(r"%([0-9A-Fa-f]{2})")
_BCP47_RE = re.compile(r"^(?:x-default|[a-z]{2,3}(?:-[A-Z][a-z]{3})?(?:-(?:[A-Z]{2}|\d{3}))?)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "canonicalize_url",
        "description": "Canonicalize a URL (scheme/host case, default ports, dot segments, slashes, percent-encoding, query sorting, tracking removal).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "force_https": {"type": "boolean"},
                "strip_www": {"type": "boolean"},
                "trailing_slash": {"type": "string", "enum": ["keep", "strip", "add"]},
                "sort_query": {"type": "boolean"},
                "drop_fragment": {"type": "boolean"},
                "strip_tracking": {"type": "boolean"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "strip_tracking_params",
        "description": "Strip tracking query parameters from a URL and report removed vs preserved parameters and byte savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "extra_deny": {"type": "array", "items": {"type": "string"}},
                "allow": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["url"],
        },
    },
    {
        "name": "compare_url_duplicates",
        "description": "Group URLs by canonical form and identify duplicate variant clusters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}},
                "strip_www": {"type": "boolean"},
                "trailing_slash": {"type": "string", "enum": ["keep", "strip", "add"]},
            },
            "required": ["urls"],
        },
    },
    {
        "name": "validate_hreflang_set",
        "description": "Validate hreflang alternate entries for BCP 47 syntax, duplicates, HTTPS URLs, self-reference, and reciprocity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_url": {"type": "string"},
                "alternates": {"type": "array", "items": {"type": "object"}},
                "peer_map": {"type": "object"},
            },
            "required": ["page_url", "alternates"],
        },
    },
    {
        "name": "batch_canonicalize_urls",
        "description": "Batch-canonicalize a list of URLs and report collapse ratio, tracking stripped, and invalid items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}},
                "force_https": {"type": "boolean"},
                "trailing_slash": {"type": "string", "enum": ["keep", "strip", "add"]},
                "strip_tracking": {"type": "boolean"},
            },
            "required": ["urls"],
        },
    },
]


def _normalize_pct(text: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        hx = match.group(1).upper()
        ch = chr(int(hx, 16))
        if _UNRESERVED_RE.match(ch):
            return ch
        return f"%{hx}"

    return _PCT_RE.sub(_repl, text)


def _is_tracking_key(key: str, extra_deny: set[str], allow: set[str]) -> bool:
    lk = key.strip().lower()
    if lk in allow:
        return False
    if lk in extra_deny or lk in _TRACKING_EXACT:
        return True
    return any(lk.startswith(pref) for pref in _TRACKING_PREFIXES)


def _normalize_path(path: str, trailing_slash: str) -> str:
    raw = path or "/"
    had_trailing = raw.endswith("/")
    collapsed = re.sub(r"/{2,}", "/", raw)
    resolved = posixpath.normpath(collapsed)
    if not resolved.startswith("/"):
        resolved = f"/{resolved}"
    if resolved == ".":
        resolved = "/"
    if trailing_slash == "add":
        if resolved != "/" and not resolved.endswith("/"):
            resolved += "/"
    elif trailing_slash == "strip":
        if resolved != "/" and resolved.endswith("/"):
            resolved = resolved.rstrip("/")
    elif had_trailing and resolved != "/" and not resolved.endswith("/"):
        resolved += "/"
    return _normalize_pct(resolved)


def canonicalize_url(
    url: str,
    force_https: bool = False,
    strip_www: bool = False,
    trailing_slash: str = "strip",
    sort_query: bool = True,
    drop_fragment: bool = True,
    strip_tracking: bool = True,
) -> dict[str, Any]:
    """Normalize a URL into its canonical form and list applied transformations."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    if trailing_slash not in ("keep", "strip", "add"):
        raise ValueError("trailing_slash must be keep, strip, or add")

    raw = url.strip()
    split = urlsplit(raw)
    if split.scheme.lower() not in ("http", "https") or not split.hostname:
        raise ValueError(f"URL must be an absolute http(s) URL: '{raw}'")

    changes: list[str] = []
    scheme = split.scheme.lower()
    if scheme != split.scheme:
        changes.append("lowercased_scheme")
    if force_https and scheme == "http":
        scheme = "https"
        changes.append("upgraded_to_https")

    host = split.hostname.lower()
    if host != split.hostname:
        changes.append("lowercased_host")
    if strip_www and host.startswith("www."):
        host = host[4:]
        changes.append("stripped_www")

    port = split.port
    if port is not None and _DEFAULT_PORTS.get(scheme) == port:
        netloc = host
        changes.append("removed_default_port")
    elif port is not None:
        netloc = f"{host}:{port}"
    else:
        netloc = host

    if ":" in host and not host.startswith("["):
        netloc = f"[{host}]:{port}" if port is not None and _DEFAULT_PORTS.get(scheme) != port else f"[{host}]"

    path = _normalize_path(split.path, trailing_slash=trailing_slash)
    if path != (split.path or "/"):
        changes.append("normalized_path")

    removed_params: list[str] = []
    pairs = parse_qsl(split.query, keep_blank_values=True)
    kept_pairs: list[tuple[str, str]] = []
    for k, v in pairs:
        if strip_tracking and _is_tracking_key(k, set(), set()):
            removed_params.append(k)
        else:
            kept_pairs.append((k, v))
    if removed_params:
        changes.append("stripped_tracking_params")
    if sort_query and len(kept_pairs) > 1:
        sorted_pairs = sorted(kept_pairs, key=lambda kv: (kv[0].lower(), kv[1]))
        if sorted_pairs != kept_pairs:
            changes.append("sorted_query_params")
        kept_pairs = sorted_pairs
    query = urlencode(kept_pairs, doseq=True)

    fragment = "" if drop_fragment else split.fragment
    if drop_fragment and split.fragment:
        changes.append("dropped_fragment")

    canonical = urlunsplit((scheme, netloc, path, query, fragment))
    return {
        "original_url": raw,
        "canonical_url": canonical,
        "changed": canonical != raw,
        "removed_tracking_params": removed_params,
        "transformations": changes,
    }


def strip_tracking_params(
    url: str,
    extra_deny: list[str] | None = None,
    allow: list[str] | None = None,
) -> dict[str, Any]:
    """Strip tracking query parameters from a URL while preserving functional params."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    raw = url.strip()
    split = urlsplit(raw)
    if split.scheme.lower() not in ("http", "https") or not split.hostname:
        raise ValueError(f"URL must be an absolute http(s) URL: '{raw}'")

    deny_set = {str(k).strip().lower() for k in (extra_deny or []) if str(k).strip()}
    allow_set = {str(k).strip().lower() for k in (allow or []) if str(k).strip()}
    stripped: list[dict[str, str]] = []
    kept: list[tuple[str, str]] = []

    for k, v in parse_qsl(split.query, keep_blank_values=True):
        if _is_tracking_key(k, deny_set, allow_set):
            stripped.append({"name": k, "value": v})
        else:
            kept.append((k, v))

    clean = urlunsplit((split.scheme, split.netloc, split.path or "/", urlencode(kept, doseq=True), split.fragment))
    return {
        "original_url": raw,
        "clean_url": clean,
        "stripped_count": len(stripped),
        "stripped_params": stripped,
        "kept_param_names": [k for k, _ in kept],
        "bytes_saved": max(0, len(raw.encode("utf-8")) - len(clean.encode("utf-8"))),
    }


def compare_url_duplicates(
    urls: list[str],
    strip_www: bool = False,
    trailing_slash: str = "strip",
) -> dict[str, Any]:
    """Group URLs by canonical form and report duplicate variant clusters."""
    if not isinstance(urls, list) or not urls:
        raise ValueError("urls must be a non-empty list of strings")
    groups: dict[str, list[str]] = defaultdict(list)
    invalid: list[dict[str, str]] = []
    for raw in urls:
        u = str(raw).strip()
        try:
            canon = canonicalize_url(u, strip_www=strip_www, trailing_slash=trailing_slash)["canonical_url"]
        except ValueError as exc:
            invalid.append({"url": u, "error": str(exc)})
            continue
        if u not in groups[canon]:
            groups[canon].append(u)

    duplicate_clusters = [
        {"canonical_url": canon, "variant_count": len(variants), "variants": variants}
        for canon, variants in sorted(groups.items())
        if len(variants) > 1
    ]
    return {
        "input_count": len(urls),
        "unique_canonical_count": len(groups),
        "duplicate_cluster_count": len(duplicate_clusters),
        "invalid_count": len(invalid),
        "duplicate_clusters": duplicate_clusters,
        "invalid_urls": invalid,
    }


def validate_hreflang_set(
    page_url: str,
    alternates: list[dict[str, Any]],
    peer_map: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Validate hreflang alternate declarations for a page."""
    if not isinstance(alternates, list) or not alternates:
        raise ValueError("alternates must be a non-empty list of {lang, url} objects")
    canon_page = canonicalize_url(page_url, trailing_slash="strip")["canonical_url"]
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    lang_counts: Counter[str] = Counter()
    has_self = False
    has_x_default = False
    normalized_alts: list[dict[str, str]] = []

    for idx, alt in enumerate(alternates):
        if not isinstance(alt, dict):
            errors.append({"code": "invalid_entry", "message": f"alternates[{idx}] must be an object"})
            continue
        lang = str(alt.get("lang", alt.get("hreflang", ""))).strip()
        href = str(alt.get("url", alt.get("href", ""))).strip()
        if not lang or not href:
            errors.append({"code": "missing_field", "message": f"alternates[{idx}] missing 'lang' or 'url'"})
            continue
        lang_counts[lang.lower()] += 1
        if lang.lower() == "x-default":
            has_x_default = True
        elif not _BCP47_RE.match(lang):
            errors.append({"code": "invalid_bcp47", "message": f"Invalid hreflang code '{lang}'"})
        try:
            canon_href = canonicalize_url(href, trailing_slash="strip")["canonical_url"]
        except ValueError:
            errors.append({"code": "invalid_url", "message": f"Invalid alternate URL '{href}'"})
            continue
        if not canon_href.startswith("https://"):
            warnings.append({"code": "non_https_alternate", "message": f"Alternate '{href}' should use HTTPS"})
        if canon_href == canon_page:
            has_self = True
        normalized_alts.append({"lang": lang, "url": canon_href})

    for lang_key, cnt in sorted(lang_counts.items()):
        if cnt > 1:
            errors.append({"code": "duplicate_lang", "message": f"Duplicate hreflang '{lang_key}' appears {cnt} times"})
    if not has_self:
        errors.append({"code": "missing_self_reference", "message": f"No hreflang alternate points back to page_url '{canon_page}'"})
    if not has_x_default:
        warnings.append({"code": "missing_x_default", "message": "Consider adding an 'x-default' fallback alternate"})

    if isinstance(peer_map, dict):
        for alt in normalized_alts:
            target = alt["url"]
            if target == canon_page or target not in peer_map:
                continue
            peer_urls = set()
            for entry in peer_map[target]:
                if isinstance(entry, dict) and entry.get("url"):
                    try:
                        peer_urls.add(canonicalize_url(str(entry["url"]), trailing_slash="strip")["canonical_url"])
                    except ValueError:
                        continue
            if canon_page not in peer_urls:
                errors.append({"code": "missing_return_tag", "message": f"Peer '{target}' does not link back to '{canon_page}'"})

    score = max(0, 100 - len(errors) * 20 - len(warnings) * 5)
    verdict = "invalid" if errors else "warning" if warnings else "valid"
    return {
        "page_url": canon_page,
        "verdict": verdict,
        "score": score,
        "alternate_count": len(normalized_alts),
        "has_self_reference": has_self,
        "has_x_default": has_x_default,
        "errors": errors,
        "warnings": warnings,
    }


def batch_canonicalize_urls(
    urls: list[str],
    force_https: bool = False,
    trailing_slash: str = "strip",
    strip_tracking: bool = True,
) -> dict[str, Any]:
    """Batch-canonicalize URLs and return deduplication and error summary."""
    if not isinstance(urls, list) or not urls:
        raise ValueError("urls must be a non-empty list of strings")
    results: list[dict[str, Any]] = []
    invalid: list[dict[str, str]] = []
    unique_before = len(set(str(u).strip() for u in urls))
    unique_after_set: set[str] = set()
    tracking_removed_total = 0

    for raw in urls:
        try:
            res = canonicalize_url(str(raw), force_https=force_https, trailing_slash=trailing_slash, strip_tracking=strip_tracking)
        except ValueError as exc:
            invalid.append({"url": str(raw), "error": str(exc)})
            continue
        results.append(res)
        unique_after_set.add(res["canonical_url"])
        tracking_removed_total += len(res["removed_tracking_params"])

    unique_after = len(unique_after_set)
    collapse_pct = round(((unique_before - unique_after) / unique_before) * 100.0, 2) if unique_before else 0.0
    return {
        "total_urls": len(urls),
        "valid_count": len(results),
        "invalid_count": len(invalid),
        "unique_before": unique_before,
        "unique_after": unique_after,
        "collapse_ratio_pct": collapse_pct,
        "tracking_params_removed": tracking_removed_total,
        "results": results,
        "invalid": invalid,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "canonicalize_url":
            res = canonicalize_url(
                args["url"],
                force_https=bool(args.get("force_https", False)),
                strip_www=bool(args.get("strip_www", False)),
                trailing_slash=str(args.get("trailing_slash", "strip")),
                sort_query=bool(args.get("sort_query", True)),
                drop_fragment=bool(args.get("drop_fragment", True)),
                strip_tracking=bool(args.get("strip_tracking", True)),
            )
        elif tool_name == "strip_tracking_params":
            res = strip_tracking_params(args["url"], extra_deny=args.get("extra_deny"), allow=args.get("allow"))
        elif tool_name == "compare_url_duplicates":
            res = compare_url_duplicates(
                args["urls"],
                strip_www=bool(args.get("strip_www", False)),
                trailing_slash=str(args.get("trailing_slash", "strip")),
            )
        elif tool_name == "validate_hreflang_set":
            res = validate_hreflang_set(args["page_url"], args["alternates"], peer_map=args.get("peer_map"))
        elif tool_name == "batch_canonicalize_urls":
            res = batch_canonicalize_urls(
                args["urls"],
                force_https=bool(args.get("force_https", False)),
                trailing_slash=str(args.get("trailing_slash", "strip")),
                strip_tracking=bool(args.get("strip_tracking", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline URL canonicalizer lab")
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
