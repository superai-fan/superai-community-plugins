"""Pure-stdlib offline HTTP redirect chain simulator, rule auditor, and flattener."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

PLUGIN_ID = "superai-redirect-chain-sim"

_STATUS_META: dict[int, dict[str, Any]] = {
    301: {
        "name": "Moved Permanently",
        "permanent": True,
        "cacheable_by_default": True,
        "seo_passes_equity": True,
        "changes_post_to_get": True,
        "preserves_method": False,
        "notes": "Use for permanent GET page moves; prefer 308 if non-GET methods must be preserved.",
    },
    302: {
        "name": "Found",
        "permanent": False,
        "cacheable_by_default": False,
        "seo_passes_equity": False,
        "changes_post_to_get": True,
        "preserves_method": False,
        "notes": "Temporary redirect; browsers often turn POST into GET.",
    },
    303: {
        "name": "See Other",
        "permanent": False,
        "cacheable_by_default": False,
        "seo_passes_equity": False,
        "changes_post_to_get": True,
        "preserves_method": False,
        "notes": "Explicitly instructs client to follow up with GET (ideal for Post/Redirect/Get).",
    },
    307: {
        "name": "Temporary Redirect",
        "permanent": False,
        "cacheable_by_default": False,
        "seo_passes_equity": False,
        "changes_post_to_get": False,
        "preserves_method": True,
        "notes": "Temporary redirect preserving HTTP method and request body.",
    },
    308: {
        "name": "Permanent Redirect",
        "permanent": True,
        "cacheable_by_default": True,
        "seo_passes_equity": True,
        "changes_post_to_get": False,
        "preserves_method": True,
        "notes": "Permanent redirect preserving HTTP method and request body.",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "trace_redirect",
        "description": "Trace a URL through an ordered list of HTTP redirect rules, detecting loops, long chains, downgrades, and query drops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "rules": {"type": "array", "items": {"type": "object"}},
                "method": {"type": "string"},
                "max_hops": {"type": "integer"},
            },
            "required": ["url", "rules"],
        },
    },
    {
        "name": "batch_trace_redirects",
        "description": "Batch-trace a list of URLs through redirect rules and return aggregate loop/downgrade/hop metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array", "items": {"type": "object"}},
                "method": {"type": "string"},
                "max_hops": {"type": "integer"},
            },
            "required": ["urls", "rules"],
        },
    },
    {
        "name": "audit_redirect_rules",
        "description": "Audit redirect rules for duplicates, shadowing, self-loops, invalid regexes, scheme downgrades, and chain depth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
                "base_url": {"type": "string"},
                "max_hops": {"type": "integer"},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "flatten_redirect_rules",
        "description": "Collapse multi-hop redirect chains into direct single-hop rules while flagging unresolvable loops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
                "base_url": {"type": "string"},
                "max_hops": {"type": "integer"},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "explain_status_behavior",
        "description": "Explain HTTP redirect status code semantics (301/302/303/307/308) for a given request method.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "integer"},
                "method": {"type": "string"},
            },
            "required": ["status"],
        },
    },
]


def _normalize_rule(raw: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"rule[{index}] must be an object")
    src = str(raw.get("from", raw.get("source", ""))).strip()
    dst = str(raw.get("to", raw.get("target", ""))).strip()
    if not src or not dst:
        raise ValueError(f"rule[{index}] must specify non-empty 'from' and 'to'")
    status = int(raw.get("status", 301))
    if status not in _STATUS_META:
        raise ValueError(f"rule[{index}] status must be one of: {sorted(_STATUS_META)}")
    match_type = str(raw.get("match_type", "auto")).lower()
    if match_type == "auto":
        if raw.get("regex"):
            match_type = "regex"
        elif src.endswith("*"):
            match_type = "prefix"
        else:
            match_type = "exact"
    if match_type not in ("exact", "prefix", "regex"):
        raise ValueError(f"rule[{index}] match_type must be exact, prefix, or regex")
    preserve_query = bool(raw.get("preserve_query", True))
    return {
        "index": index,
        "from": src,
        "to": dst,
        "status": status,
        "match_type": match_type,
        "preserve_query": preserve_query,
    }


def _match_and_rewrite(url: str, rule: dict[str, Any]) -> str | None:
    """If url matches rule, return rewritten absolute URL target; else None."""
    split = urlsplit(url)
    path = split.path or "/"
    src = rule["from"]
    dst = rule["to"]
    mtype = rule["match_type"]
    full_target: str | None = None

    if mtype == "exact":
        if "://" in src:
            src_base = urlunsplit((split.scheme, split.netloc, path, "", ""))
            if src_base == src.rstrip("/") or url == src:
                full_target = dst
        elif path == src or (src != "/" and path.rstrip("/") == src.rstrip("/")):
            full_target = dst
    elif mtype == "prefix":
        prefix = src[:-1] if src.endswith("*") else src
        target_str = url if "://" in prefix else path
        if target_str.startswith(prefix):
            rest = target_str[len(prefix) :]
            if "*" in dst:
                full_target = dst.replace("*", rest, 1)
            elif "$1" in dst:
                full_target = dst.replace("$1", rest)
            else:
                full_target = dst
    elif mtype == "regex":
        pattern = re.compile(src)
        target_str = url if "://" in src else path
        m = pattern.search(target_str)
        if m:
            full_target = pattern.sub(dst, target_str, count=1)

    if full_target is None:
        return None

    resolved = urljoin(url, full_target)
    rs = urlsplit(resolved)
    if rule["preserve_query"] and split.query and not rs.query:
        resolved = urlunsplit((rs.scheme, rs.netloc, rs.path, split.query, rs.fragment))
    return resolved


def _next_method(status: int, method: str) -> tuple[str, bool]:
    upper = method.upper()
    meta = _STATUS_META[status]
    if meta["preserves_method"]:
        return upper, False
    if status == 303 and upper not in ("GET", "HEAD"):
        return "GET", True
    if status in (301, 302) and upper == "POST":
        return "GET", True
    return upper, False


def _ensure_abs_url(url: str, base_url: str = "https://example.com") -> str:
    if "://" in url:
        return url
    return urljoin(base_url, url if url.startswith("/") else f"/{url}")


def trace_redirect(
    url: str,
    rules: list[dict[str, Any]],
    method: str = "GET",
    max_hops: int = 10,
) -> dict[str, Any]:
    """Trace a single URL through ordered redirect rules."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    if not isinstance(rules, list):
        raise ValueError("rules must be a list of rule objects")
    if max_hops <= 0:
        raise ValueError("max_hops must be positive")

    norm_rules = [_normalize_rule(r, idx) for idx, r in enumerate(rules)]
    current_url = _ensure_abs_url(url.strip())
    current_method = method.upper()
    visited: dict[str, int] = {current_url: 0}
    hops: list[dict[str, Any]] = []
    warnings: list[str] = []
    loop_detected = False
    max_hops_exceeded = False
    scheme_downgrade = False
    query_dropped = False
    method_changed = False

    for hop_num in range(1, max_hops + 1):
        matched_rule = None
        next_url = None
        for rule in norm_rules:
            try:
                rewritten = _match_and_rewrite(current_url, rule)
            except re.error as exc:
                warnings.append(f"invalid_regex_rule_{rule['index']}: {exc}")
                continue
            if rewritten is not None:
                matched_rule = rule
                next_url = rewritten
                break
        if matched_rule is None or next_url is None:
            break

        cur_split = urlsplit(current_url)
        nxt_split = urlsplit(next_url)
        downgraded = cur_split.scheme.lower() == "https" and nxt_split.scheme.lower() == "http"
        dropped_q = bool(cur_split.query) and not bool(nxt_split.query)
        nxt_method, changed_m = _next_method(matched_rule["status"], current_method)

        if downgraded:
            scheme_downgrade = True
            warnings.append(f"hop_{hop_num}_scheme_downgrade")
        if dropped_q:
            query_dropped = True
            warnings.append(f"hop_{hop_num}_query_dropped")
        if changed_m:
            method_changed = True
            warnings.append(f"hop_{hop_num}_method_changed_{current_method}_to_{nxt_method}")

        hops.append({
            "hop": hop_num,
            "rule_index": matched_rule["index"],
            "status": matched_rule["status"],
            "from": current_url,
            "to": next_url,
            "method_before": current_method,
            "method_after": nxt_method,
            "scheme_downgrade": downgraded,
            "query_dropped": dropped_q,
        })

        current_url = next_url
        current_method = nxt_method
        if current_url in visited:
            loop_detected = True
            warnings.append(f"redirect_loop_to_hop_{visited[current_url]}")
            break
        visited[current_url] = hop_num
    else:
        max_hops_exceeded = True
        warnings.append("max_hops_exceeded")

    return {
        "start_url": _ensure_abs_url(url.strip()),
        "final_url": current_url,
        "final_method": current_method,
        "hop_count": len(hops),
        "loop_detected": loop_detected,
        "max_hops_exceeded": max_hops_exceeded,
        "scheme_downgrade": scheme_downgrade,
        "query_dropped": query_dropped,
        "method_changed": method_changed,
        "hops": hops,
        "warnings": sorted(set(warnings)),
    }


def batch_trace_redirects(
    urls: list[str],
    rules: list[dict[str, Any]],
    method: str = "GET",
    max_hops: int = 10,
) -> dict[str, Any]:
    """Trace multiple URLs through redirect rules and summarize health."""
    if not isinstance(urls, list) or not urls:
        raise ValueError("urls must be a non-empty list of strings")
    results = [trace_redirect(str(u), rules, method=method, max_hops=max_hops) for u in urls]
    loops = sum(1 for r in results if r["loop_detected"])
    multi_hop = sum(1 for r in results if r["hop_count"] > 1)
    downgrades = sum(1 for r in results if r["scheme_downgrade"])
    unchanged = sum(1 for r in results if r["hop_count"] == 0)
    return {
        "total_urls": len(results),
        "unchanged_count": unchanged,
        "single_hop_count": sum(1 for r in results if r["hop_count"] == 1),
        "multi_hop_count": multi_hop,
        "loop_count": loops,
        "downgrade_count": downgrades,
        "results": results,
    }


def audit_redirect_rules(
    rules: list[dict[str, Any]],
    base_url: str = "https://example.com",
    max_hops: int = 10,
) -> dict[str, Any]:
    """Audit redirect rules for structural flaws, loops, shadowing, and chains."""
    if not isinstance(rules, list):
        raise ValueError("rules must be a list of rule objects")
    norm_rules = [_normalize_rule(r, idx) for idx, r in enumerate(rules)]
    issues: list[dict[str, Any]] = []
    seen_sources: Counter[str] = Counter()

    for rule in norm_rules:
        seen_sources[rule["from"]] += 1
        if rule["match_type"] == "regex":
            try:
                re.compile(rule["from"])
            except re.error as exc:
                issues.append({"severity": "error", "code": "invalid_regex", "rule_index": rule["index"], "message": str(exc)})
                continue

        if rule["match_type"] == "exact":
            start = _ensure_abs_url(rule["from"], base_url)
            traced = trace_redirect(start, rules, max_hops=max_hops)
            if traced["hops"] and traced["hops"][0]["rule_index"] != rule["index"]:
                issues.append({
                    "severity": "warning",
                    "code": "shadowed_rule",
                    "rule_index": rule["index"],
                    "message": f"Rule shadowed by earlier rule[{traced['hops'][0]['rule_index']}]",
                })
            if traced["loop_detected"]:
                issues.append({"severity": "error", "code": "redirect_loop", "rule_index": rule["index"], "message": f"'{rule['from']}' enters a redirect loop"})
            elif traced["hop_count"] > 1:
                issues.append({
                    "severity": "warning",
                    "code": "multi_hop_chain",
                    "rule_index": rule["index"],
                    "message": f"'{rule['from']}' requires {traced['hop_count']} hops to reach '{traced['final_url']}'",
                })
            if traced["scheme_downgrade"]:
                issues.append({"severity": "error", "code": "scheme_downgrade", "rule_index": rule["index"], "message": f"'{rule['from']}' downgrades HTTPS to HTTP"})
        elif rule["from"] == rule["to"]:
            issues.append({"severity": "error", "code": "self_redirect", "rule_index": rule["index"], "message": "Rule redirects to itself"})

    for src, cnt in sorted(seen_sources.items()):
        if cnt > 1:
            issues.append({"severity": "warning", "code": "duplicate_source", "rule_index": -1, "message": f"Source pattern '{src}' defined {cnt} times"})

    weights = {"error": 20, "warning": 8}
    score = max(0, 100 - sum(weights.get(i["severity"], 5) for i in issues))
    verdict = "invalid" if any(i["severity"] == "error" for i in issues) else "warning" if issues else "valid"
    return {
        "rule_count": len(norm_rules),
        "verdict": verdict,
        "score": score,
        "issue_count": len(issues),
        "issues": issues,
    }


def flatten_redirect_rules(
    rules: list[dict[str, Any]],
    base_url: str = "https://example.com",
    max_hops: int = 10,
) -> dict[str, Any]:
    """Flatten multi-hop exact redirect chains into single direct hops."""
    if not isinstance(rules, list):
        raise ValueError("rules must be a list of rule objects")
    norm_rules = [_normalize_rule(r, idx) for idx, r in enumerate(rules)]
    flattened: list[dict[str, Any]] = []
    unresolved_loops: list[dict[str, Any]] = []
    hops_eliminated = 0

    for rule in norm_rules:
        if rule["match_type"] != "exact":
            flattened.append({
                "from": rule["from"],
                "to": rule["to"],
                "status": rule["status"],
                "match_type": rule["match_type"],
                "preserve_query": rule["preserve_query"],
            })
            continue
        start = _ensure_abs_url(rule["from"], base_url)
        traced = trace_redirect(start, rules, max_hops=max_hops)
        if traced["loop_detected"] or traced["max_hops_exceeded"]:
            unresolved_loops.append({"from": rule["from"], "reason": "loop" if traced["loop_detected"] else "max_hops_exceeded"})
            continue
        final_split = urlsplit(traced["final_url"])
        base_split = urlsplit(base_url)
        if final_split.scheme == base_split.scheme and final_split.netloc == base_split.netloc:
            target = final_split.path + (f"?{final_split.query}" if final_split.query else "")
        else:
            target = traced["final_url"]
        if traced["hop_count"] > 1:
            hops_eliminated += traced["hop_count"] - 1
        statuses = [h["status"] for h in traced["hops"]]
        eff_status = rule["status"]
        if any(not _STATUS_META[s]["permanent"] for s in statuses):
            eff_status = next(s for s in statuses if not _STATUS_META[s]["permanent"])
        flattened.append({
            "from": rule["from"],
            "to": target,
            "status": eff_status,
            "match_type": "exact",
            "preserve_query": rule["preserve_query"],
        })

    return {
        "input_rule_count": len(norm_rules),
        "output_rule_count": len(flattened),
        "hops_eliminated": hops_eliminated,
        "unresolved_loops": unresolved_loops,
        "rules": flattened,
    }


def explain_status_behavior(status: int, method: str = "POST") -> dict[str, Any]:
    """Explain HTTP redirect status semantics for a given request method."""
    code = int(status)
    if code not in _STATUS_META:
        raise ValueError(f"Unsupported redirect status {code}. Supported: {sorted(_STATUS_META)}")
    meta = _STATUS_META[code]
    next_m, changed = _next_method(code, method)
    return {
        "status": code,
        "method_input": method.upper(),
        "method_after_redirect": next_m,
        "method_changed": changed,
        **meta,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "trace_redirect":
            res = trace_redirect(
                args["url"],
                args["rules"],
                method=str(args.get("method", "GET")),
                max_hops=int(args.get("max_hops", 10)),
            )
        elif tool_name == "batch_trace_redirects":
            res = batch_trace_redirects(
                args["urls"],
                args["rules"],
                method=str(args.get("method", "GET")),
                max_hops=int(args.get("max_hops", 10)),
            )
        elif tool_name == "audit_redirect_rules":
            res = audit_redirect_rules(
                args["rules"],
                base_url=str(args.get("base_url", "https://example.com")),
                max_hops=int(args.get("max_hops", 10)),
            )
        elif tool_name == "flatten_redirect_rules":
            res = flatten_redirect_rules(
                args["rules"],
                base_url=str(args.get("base_url", "https://example.com")),
                max_hops=int(args.get("max_hops", 10)),
            )
        elif tool_name == "explain_status_behavior":
            res = explain_status_behavior(int(args["status"]), method=str(args.get("method", "POST")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTTP redirect chain simulator")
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
