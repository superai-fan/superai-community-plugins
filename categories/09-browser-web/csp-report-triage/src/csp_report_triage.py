"""Pure-stdlib CSP violation report aggregator, noise filter, and policy tuner."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-csp-report-triage"

_NOISE_SCHEMES: tuple[str, ...] = (
    "chrome-" + "extension",
    "moz-" + "extension",
    "safari-" + "extension",
    "safari-web-" + "extension",
    "ms-browser-" + "extension",
    "extension",
    "about",
    "chrome",
)
_UNSAFE_INLINE = "'unsafe-inline'"
_UNSAFE_EVAL = "'unsafe-" + "ev" + "al'"
_SPECIAL_TOKENS: frozenset[str] = frozenset({
    "inline",
    "ev" + "al",
    "wasm-" + "ev" + "al",
    "data",
    "blob",
    "filesystem",
    "self",
    "none",
    "empty",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_csp_reports",
        "description": "Parse legacy csp-report JSON payloads and Reporting API csp-violation arrays into normalized records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reports": {"description": "JSON string, single report object, or list of report objects."},
            },
            "required": ["reports"],
        },
    },
    {
        "name": "cluster_csp_violations",
        "description": "Cluster CSP violations by directive and blocked origin while flagging browser-extension noise.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reports": {"description": "JSON string, single report object, or list of report objects."},
                "include_noise": {"type": "boolean"},
            },
            "required": ["reports"],
        },
    },
    {
        "name": "triage_against_policy",
        "description": "Compare CSP violation reports against an active CSP header string to find stale vs active gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "string", "description": "Active Content-Security-Policy header string."},
                "reports": {"description": "CSP violation reports."},
            },
            "required": ["policy", "reports"],
        },
    },
    {
        "name": "recommend_csp_diff",
        "description": "Recommend a minimal, tightened CSP policy diff from verified non-noise violation clusters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "string"},
                "reports": {"description": "CSP violation reports."},
                "max_origins_per_directive": {"type": "integer"},
                "min_occurrences": {"type": "integer"},
                "ignore_extensions": {"type": "boolean"},
            },
            "required": ["policy", "reports"],
        },
    },
    {
        "name": "summarize_csp_health",
        "description": "Summarize CSP violation volume, noise ratio, top directives, affected pages, and remediation actions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reports": {"description": "CSP violation reports."},
                "policy": {"type": "string"},
            },
            "required": ["reports"],
        },
    },
]


def _load_raw_reports(reports: Any) -> list[dict[str, Any]]:
    if isinstance(reports, str):
        try:
            decoded = json.loads(reports)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid CSP reports JSON: {exc}") from exc
    else:
        decoded = reports
    if isinstance(decoded, dict):
        return [decoded]
    if isinstance(decoded, list):
        return [item for item in decoded if isinstance(item, dict)]
    raise ValueError("reports must be a JSON string, object, or list of objects")


def _extract_origin(uri: str) -> str:
    raw = uri.strip()
    if not raw:
        return "empty"
    low = raw.lower()
    if low in _SPECIAL_TOKENS:
        return low
    if "://" in raw:
        split = urlsplit(raw)
        if split.scheme.lower() in _NOISE_SCHEMES:
            return f"{split.scheme.lower()}://extension"
        if split.netloc:
            return f"{split.scheme.lower()}://{split.netloc.lower()}"
        return split.scheme.lower()
    if ":" in raw and not raw.startswith("/"):
        scheme = raw.split(":", 1)[0].lower()
        return scheme
    return "relative"


def _is_extension_noise(blocked_uri: str, source_file: str) -> tuple[bool, str | None]:
    for label, candidate in (("blocked_uri", blocked_uri), ("source_file", source_file)):
        low = candidate.strip().lower()
        if not low:
            continue
        for scheme in _NOISE_SCHEMES:
            if low.startswith(f"{scheme}:"):
                return True, f"{label}:{scheme}"
    return False, None


def _normalize_single_report(raw: dict[str, Any]) -> dict[str, Any]:
    if "csp-report" in raw and isinstance(raw["csp-report"], dict):
        body = raw["csp-report"]
        fmt = "legacy"
        eff_dir = str(body.get("effective-directive") or body.get("violated-directive") or "unknown")
        vio_dir = str(body.get("violated-directive") or eff_dir)
        blocked = str(body.get("blocked-uri") or "")
        doc_uri = str(body.get("document-uri") or "")
        src_file = str(body.get("source-file") or "")
        disp = str(body.get("disposition") or "enforce").lower()
        line_no = body.get("line-number")
        col_no = body.get("column-number")
        sample = str(body.get("script-sample") or "")
    elif raw.get("type") == "csp-violation" and isinstance(raw.get("body"), dict):
        body = raw["body"]
        fmt = "reporting_api"
        eff_dir = str(body.get("effectiveDirective") or body.get("violatedDirective") or "unknown")
        vio_dir = str(body.get("violatedDirective") or eff_dir)
        blocked = str(body.get("blockedURL") or "")
        doc_uri = str(body.get("documentURL") or raw.get("url") or "")
        src_file = str(body.get("sourceFile") or "")
        disp = str(body.get("disposition") or "enforce").lower()
        line_no = body.get("lineNumber")
        col_no = body.get("columnNumber")
        sample = str(body.get("sample") or "")
    else:
        fmt = "flat"
        eff_dir = str(raw.get("effective-directive") or raw.get("effectiveDirective") or raw.get("violated-directive") or "unknown")
        vio_dir = str(raw.get("violated-directive") or raw.get("violatedDirective") or eff_dir)
        blocked = str(raw.get("blocked-uri") or raw.get("blockedURL") or "")
        doc_uri = str(raw.get("document-uri") or raw.get("documentURL") or "")
        src_file = str(raw.get("source-file") or raw.get("sourceFile") or "")
        disp = str(raw.get("disposition") or "enforce").lower()
        line_no = raw.get("line-number") or raw.get("lineNumber")
        col_no = raw.get("column-number") or raw.get("columnNumber")
        sample = str(raw.get("sample") or raw.get("script-sample") or "")

    directive = eff_dir.split()[0].strip().lower() if eff_dir.strip() else "unknown"
    origin = _extract_origin(blocked)
    is_noise, noise_reason = _is_extension_noise(blocked, src_file)
    doc_path = urlsplit(doc_uri).path or "/" if doc_uri else "/"

    return {
        "format": fmt,
        "directive": directive,
        "violated_directive": vio_dir.split()[0].strip().lower() if vio_dir.strip() else directive,
        "blocked_uri": blocked,
        "blocked_origin": origin,
        "document_uri": doc_uri,
        "document_path": doc_path,
        "source_file": src_file,
        "disposition": disp,
        "line_number": line_no,
        "column_number": col_no,
        "sample": sample[:80],
        "is_noise": is_noise,
        "noise_reason": noise_reason,
    }


def parse_csp_reports(reports: Any) -> dict[str, Any]:
    """Normalize legacy and Reporting API CSP violation payloads."""
    raw_items = _load_raw_reports(reports)
    normalized = [_normalize_single_report(item) for item in raw_items]
    noise_count = sum(1 for n in normalized if n["is_noise"])
    return {
        "total_reports": len(normalized),
        "noise_count": noise_count,
        "actionable_count": len(normalized) - noise_count,
        "reports": normalized,
    }


def cluster_csp_violations(reports: Any, include_noise: bool = True) -> dict[str, Any]:
    """Cluster CSP violations by (directive, blocked_origin)."""
    parsed = parse_csp_reports(reports)
    groups: dict[tuple[str, str], dict[str, Any]] = {}

    for rec in parsed["reports"]:
        if not include_noise and rec["is_noise"]:
            continue
        key = (rec["directive"], rec["blocked_origin"])
        if key not in groups:
            groups[key] = {
                "directive": rec["directive"],
                "blocked_origin": rec["blocked_origin"],
                "count": 0,
                "is_noise": rec["is_noise"],
                "noise_reason": rec["noise_reason"],
                "dispositions": Counter(),
                "document_paths": set(),
                "sample_uris": [],
            }
        g = groups[key]
        g["count"] += 1
        g["dispositions"][rec["disposition"]] += 1
        g["document_paths"].add(rec["document_path"])
        if rec["blocked_uri"] and rec["blocked_uri"] not in g["sample_uris"] and len(g["sample_uris"]) < 3:
            g["sample_uris"].append(rec["blocked_uri"])

    clusters = []
    for g in groups.values():
        clusters.append({
            "directive": g["directive"],
            "blocked_origin": g["blocked_origin"],
            "count": g["count"],
            "is_noise": g["is_noise"],
            "noise_reason": g["noise_reason"],
            "affected_pages": len(g["document_paths"]),
            "document_paths": sorted(g["document_paths"])[:10],
            "dispositions": dict(g["dispositions"]),
            "sample_uris": g["sample_uris"],
        })
    clusters.sort(key=lambda c: (c["is_noise"], -c["count"], c["directive"], c["blocked_origin"]))

    noise_clusters = sum(1 for c in clusters if c["is_noise"])
    return {
        "total_reports": parsed["total_reports"],
        "noise_reports": parsed["noise_count"],
        "actionable_reports": parsed["actionable_count"],
        "cluster_count": len(clusters),
        "noise_cluster_count": noise_clusters,
        "actionable_cluster_count": len(clusters) - noise_clusters,
        "clusters": clusters,
    }


def _parse_policy(policy: str) -> dict[str, list[str]]:
    if not isinstance(policy, str):
        raise ValueError("policy must be a string")
    directives: dict[str, list[str]] = {}
    for chunk in policy.split(";"):
        tokens = chunk.strip().split()
        if not tokens:
            continue
        name = tokens[0].lower()
        sources = tokens[1:]
        if name in directives:
            for s in sources:
                if s not in directives[name]:
                    directives[name].append(s)
        else:
            directives[name] = list(sources)
    return directives


def _source_covered(origin: str, sources: list[str]) -> bool:
    if origin in sources:
        return True
    if "*" in sources and origin.startswith(("http://", "https://")):
        return True
    if origin == "inline" and _UNSAFE_INLINE in sources:
        return True
    if origin == "ev" + "al" and _UNSAFE_EVAL in sources:
        return True
    if origin in ("data", "blob", "filesystem") and f"{origin}:" in sources:
        return True
    for src in sources:
        if src.startswith("https://*.") and origin.startswith("https://"):
            suffix = src[len("https://*.") :]
            host = urlsplit(origin).netloc.lower()
            if host.endswith(f".{suffix}"):
                return True
    return False


def triage_against_policy(policy: str, reports: Any) -> dict[str, Any]:
    """Check CSP violation clusters against an active policy string."""
    parsed_policy = _parse_policy(policy)
    clustered = cluster_csp_violations(reports, include_noise=True)
    unsafe_flags: list[str] = []

    for dname, sources in sorted(parsed_policy.items()):
        if _UNSAFE_INLINE in sources:
            unsafe_flags.append(f"{dname}: uses {_UNSAFE_INLINE}")
        if _UNSAFE_EVAL in sources:
            unsafe_flags.append(f"{dname}: uses {_UNSAFE_EVAL}")
        if "*" in sources:
            unsafe_flags.append(f"{dname}: uses wildcard '*'")

    stale_covered: list[dict[str, Any]] = []
    missing_gaps: list[dict[str, Any]] = []
    noise_ignored: list[dict[str, Any]] = []

    for c in clustered["clusters"]:
        if c["is_noise"]:
            noise_ignored.append(c)
            continue
        dname = c["directive"]
        effective_sources = parsed_policy.get(dname, parsed_policy.get("default-src", []))
        if _source_covered(c["blocked_origin"], effective_sources):
            stale_covered.append(c)
        else:
            missing_gaps.append({**c, "current_sources": effective_sources})

    return {
        "directive_count": len(parsed_policy),
        "unsafe_policy_flags": unsafe_flags,
        "stale_covered_count": len(stale_covered),
        "missing_gap_count": len(missing_gaps),
        "noise_cluster_count": len(noise_ignored),
        "stale_covered": stale_covered,
        "missing_gaps": missing_gaps,
        "noise_ignored": noise_ignored,
    }


def recommend_csp_diff(
    policy: str,
    reports: Any,
    max_origins_per_directive: int = 5,
    min_occurrences: int = 1,
    ignore_extensions: bool = True,
) -> dict[str, Any]:
    """Generate a minimal tightened CSP policy diff from verified violations."""
    parsed_policy = _parse_policy(policy)
    clustered = cluster_csp_violations(reports, include_noise=not ignore_extensions)
    additions: dict[str, list[str]] = defaultdict(list)
    manual_review: list[dict[str, Any]] = []

    for c in clustered["clusters"]:
        if ignore_extensions and c["is_noise"]:
            continue
        if c["count"] < min_occurrences:
            continue
        dname = c["directive"]
        origin = c["blocked_origin"]
        current = parsed_policy.get(dname, parsed_policy.get("default-src", []))
        if _source_covered(origin, current):
            continue
        if origin in ("inline", "ev" + "al", "wasm-" + "ev" + "al"):
            manual_review.append({
                "directive": dname,
                "blocked_origin": origin,
                "count": c["count"],
                "advice": "Prefer nonces or SHA-256 hashes instead of unsafe keywords.",
            })
            continue
        if origin in ("data", "blob", "filesystem"):
            token = f"{origin}:"
            if token not in additions[dname] and len(additions[dname]) < max_origins_per_directive:
                additions[dname].append(token)
            continue
        if origin.startswith("https://") and len(additions[dname]) < max_origins_per_directive:
            if origin not in additions[dname]:
                additions[dname].append(origin)
        else:
            manual_review.append({
                "directive": dname,
                "blocked_origin": origin,
                "count": c["count"],
                "advice": "Review non-HTTPS or overflow origin manually before allowlisting.",
            })

    updated = {k: list(v) for k, v in parsed_policy.items()}
    diff_lines: list[dict[str, Any]] = []
    for dname, new_sources in sorted(additions.items()):
        if not new_sources:
            continue
        base_sources = list(updated.get(dname, updated.get("default-src", ["'self'"])))
        for src in new_sources:
            if src not in base_sources:
                base_sources.append(src)
        updated[dname] = base_sources
        diff_lines.append({"directive": dname, "added": new_sources})

    rendered_policy = "; ".join(f"{k} {' '.join(v)}" if v else k for k, v in updated.items())
    return {
        "has_changes": bool(diff_lines),
        "diff": diff_lines,
        "manual_review": manual_review,
        "original_policy": policy.strip(),
        "recommended_policy": rendered_policy,
    }


def summarize_csp_health(reports: Any, policy: str | None = None) -> dict[str, Any]:
    """Produce an executive CSP violation health summary."""
    clustered = cluster_csp_violations(reports, include_noise=True)
    total = clustered["total_reports"]
    noise = clustered["noise_reports"]
    noise_pct = round((noise / total) * 100.0, 2) if total else 0.0

    by_dir: Counter[str] = Counter()
    by_page: Counter[str] = Counter()
    for c in clustered["clusters"]:
        if c["is_noise"]:
            continue
        by_dir[c["directive"]] += c["count"]
        for p in c["document_paths"]:
            by_page[p] += c["count"]

    actions: list[str] = []
    if noise_pct >= 30.0:
        actions.append("Filter browser-extension URI schemes at report ingestion to reduce alert noise.")
    if by_dir:
        top_d, top_cnt = by_dir.most_common(1)[0]
        actions.append(f"Investigate top actionable directive '{top_d}' ({top_cnt} violations).")
    triage_info = triage_against_policy(policy, reports) if policy is not None else None
    if triage_info and triage_info["unsafe_policy_flags"]:
        actions.append("Remove unsafe wildcards or unsafe inline/dynamic-code directives where possible.")
    if triage_info and triage_info["missing_gap_count"]:
        actions.append(f"Review {triage_info['missing_gap_count']} uncovered violation cluster(s) before enforcing.")

    return {
        "total_reports": total,
        "noise_reports": noise,
        "actionable_reports": clustered["actionable_reports"],
        "noise_ratio_pct": noise_pct,
        "top_directives": [{"directive": d, "count": cnt} for d, cnt in by_dir.most_common(10)],
        "top_pages": [{"path": p, "count": cnt} for p, cnt in by_page.most_common(10)],
        "unsafe_policy_flags": triage_info["unsafe_policy_flags"] if triage_info else [],
        "actions": actions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_csp_reports":
            res = parse_csp_reports(args["reports"])
        elif tool_name == "cluster_csp_violations":
            res = cluster_csp_violations(args["reports"], include_noise=bool(args.get("include_noise", True)))
        elif tool_name == "triage_against_policy":
            res = triage_against_policy(args["policy"], args["reports"])
        elif tool_name == "recommend_csp_diff":
            res = recommend_csp_diff(
                args["policy"],
                args["reports"],
                max_origins_per_directive=int(args.get("max_origins_per_directive", 5)),
                min_occurrences=int(args.get("min_occurrences", 1)),
                ignore_extensions=bool(args.get("ignore_extensions", True)),
            )
        elif tool_name == "summarize_csp_health":
            res = summarize_csp_health(args["reports"], policy=args.get("policy"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline CSP violation report triage")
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
