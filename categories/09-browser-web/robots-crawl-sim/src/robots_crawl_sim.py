"""Pure-stdlib RFC 9309 robots.txt parser, validator, simulator, and generator."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any
from urllib.parse import quote, unquote, urlsplit

PLUGIN_ID = "superai-robots-crawl-sim"

_GOOGLEBOT_MAX_BYTES = 500 * 1024
_KNOWN_DIRECTIVES: frozenset[str] = frozenset({
    "user-agent",
    "allow",
    "disallow",
    "sitemap",
    "crawl-delay",
    "host",
})
_UNRESERVED_RE = re.compile(r"^[A-Za-z0-9\-._~]$")
_PCT_RE = re.compile(r"%([0-9A-Fa-f]{2})")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_robots_txt",
        "description": "Parse RFC 9309 robots.txt text into user-agent groups, rules, sitemaps, and syntax notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw robots.txt content."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "validate_robots_txt",
        "description": "Validate robots.txt syntax, sitemaps, crawl delays, conflicts, and shadowed rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw robots.txt content."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "simulate_crawl",
        "description": "Simulate whether a user-agent is allowed to crawl a URL or path under RFC 9309 precedence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw robots.txt content."},
                "url": {"type": "string", "description": "Full URL or path (with optional query string)."},
                "user_agent": {"type": "string", "description": "Crawler user-agent token (default: *)."},
            },
            "required": ["content", "url"],
        },
    },
    {
        "name": "batch_simulate_urls",
        "description": "Batch-test a list of URLs against one or multiple crawler user-agents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw robots.txt content."},
                "urls": {"type": "array", "items": {"type": "string"}},
                "user_agents": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["content", "urls"],
        },
    },
    {
        "name": "generate_robots_txt",
        "description": "Generate a clean RFC 9309-compliant robots.txt from structured policy groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "array", "items": {"type": "object"}},
                "sitemaps": {"type": "array", "items": {"type": "string"}},
                "comment_header": {"type": "string"},
            },
            "required": ["groups"],
        },
    },
]


def _normalize_pct(value: str) -> str:
    """Normalize percent-encoding per RFC 9309 (uppercase hex, decode unreserved chars)."""
    def _repl(match: re.Match[str]) -> str:
        hex_code = match.group(1).upper()
        char = chr(int(hex_code, 16))
        if _UNRESERVED_RE.match(char):
            return char
        return f"%{hex_code}"

    return _PCT_RE.sub(_repl, value)


def _normalize_path(url_or_path: str) -> str:
    """Extract and normalize path (+ optional query) from a URL or raw path."""
    raw = str(url_or_path).strip()
    if not raw:
        return "/"
    if "://" in raw:
        parsed = urlsplit(raw)
        path = parsed.path or "/"
        target = f"{path}?{parsed.query}" if parsed.query else path
    else:
        target = raw if raw.startswith("/") else f"/{raw}"
        target = target.split("#", 1)[0]
    safe = "/:@!$&'()*+,;=?"
    encoded = quote(unquote(target), safe=safe + "%")
    return _normalize_pct(encoded)


def _normalize_pattern(pattern: str) -> str:
    """Normalize a robots.txt rule pattern while keeping * and trailing $ intact."""
    p = pattern.strip()
    if not p:
        return ""
    if not p.startswith("/") and not p.startswith("*"):
        p = f"/{p}"
    return _normalize_pct(p)


def _compile_pattern(pattern: str) -> re.Pattern[str]:
    """Compile an RFC 9309 Allow/Disallow wildcard pattern to a regex."""
    anchored_end = pattern.endswith("$")
    body = pattern[:-1] if anchored_end else pattern
    parts = [re.escape(chunk) for chunk in body.split("*")]
    regex = "^" + ".*".join(parts) + ("$" if anchored_end else "")
    return re.compile(regex)


def _pattern_length(pattern: str) -> int:
    """Measure pattern specificity in UTF-8 bytes per RFC 9309."""
    return len(pattern.encode("utf-8"))


def _strip_comment(line: str) -> str:
    """Remove inline '#' comments from a robots.txt line."""
    idx = line.find("#")
    return line[:idx] if idx != -1 else line


def parse_robots_txt(content: str) -> dict[str, Any]:
    """Parse raw robots.txt content into structured groups, sitemaps, and syntax events."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    text = content.lstrip("\ufeff")
    lines = text.splitlines()

    groups: list[dict[str, Any]] = []
    sitemaps: list[dict[str, Any]] = []
    hosts: list[dict[str, Any]] = []
    syntax_issues: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    saw_rule_in_group = False
    comment_lines = 0

    for lineno, raw_line in enumerate(lines, start=1):
        if raw_line.lstrip().startswith("#"):
            comment_lines += 1
            continue
        cleaned = _strip_comment(raw_line).strip()
        if not cleaned:
            continue
        if ":" not in cleaned:
            syntax_issues.append({"line": lineno, "severity": "error", "code": "missing_colon", "message": f"Malformed directive without colon: {cleaned[:80]}"})
            continue

        directive_raw, value_raw = cleaned.split(":", 1)
        directive = directive_raw.strip().lower()
        value = value_raw.strip()

        if directive not in _KNOWN_DIRECTIVES:
            syntax_issues.append({"line": lineno, "severity": "warning", "code": "unknown_directive", "message": f"Unknown directive '{directive}'"})
            continue

        if directive == "sitemap":
            sitemaps.append({"line": lineno, "url": value})
            continue
        if directive == "host":
            hosts.append({"line": lineno, "value": value})
            syntax_issues.append({"line": lineno, "severity": "warning", "code": "nonstandard_directive", "message": "Directive 'Host' is non-standard under RFC 9309"})
            continue

        if directive == "user-agent":
            if not value:
                syntax_issues.append({"line": lineno, "severity": "error", "code": "empty_user_agent", "message": "Empty User-agent directive"})
                continue
            if current is None or saw_rule_in_group:
                current = {"user_agents": [value], "rules": [], "crawl_delay": None, "crawl_delay_raw": None, "start_line": lineno}
                groups.append(current)
                saw_rule_in_group = False
            else:
                current["user_agents"].append(value)
            continue

        if current is None:
            syntax_issues.append({"line": lineno, "severity": "error", "code": "orphan_directive", "message": f"Directive '{directive}' appears before any User-agent"})
            continue

        saw_rule_in_group = True
        if directive in ("allow", "disallow"):
            norm = _normalize_pattern(value)
            current["rules"].append({
                "type": directive,
                "pattern": value,
                "normalized": norm,
                "line": lineno,
            })
        elif directive == "crawl-delay":
            current["crawl_delay_raw"] = value
            try:
                delay_val = float(value)
                current["crawl_delay"] = delay_val
            except ValueError:
                syntax_issues.append({"line": lineno, "severity": "error", "code": "invalid_crawl_delay", "message": f"Invalid Crawl-delay value: '{value}'"})

    return {
        "line_count": len(lines),
        "byte_size": len(text.encode("utf-8")),
        "comment_lines": comment_lines,
        "group_count": len(groups),
        "groups": groups,
        "sitemaps": sitemaps,
        "hosts": hosts,
        "syntax_issues": syntax_issues,
    }


def validate_robots_txt(content: str) -> dict[str, Any]:
    """Validate RFC 9309 compliance, conflicts, sitemap URLs, and crawl delays."""
    parsed = parse_robots_txt(content)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for item in parsed["syntax_issues"]:
        if item["severity"] == "error":
            errors.append(item)
        else:
            warnings.append(item)

    if parsed["byte_size"] > _GOOGLEBOT_MAX_BYTES:
        warnings.append({"line": 0, "severity": "warning", "code": "size_limit", "message": f"File exceeds 500 KiB ({parsed['byte_size']} bytes)"})

    if parsed["group_count"] == 0 and parsed["line_count"] > 0:
        warnings.append({"line": 1, "severity": "warning", "code": "no_groups", "message": "No User-agent groups defined"})

    seen_agents: dict[str, int] = {}
    for group in parsed["groups"]:
        ua_label = ", ".join(group["user_agents"])
        for ua in group["user_agents"]:
            key = ua.lower()
            if key in seen_agents:
                warnings.append({
                    "line": group["start_line"],
                    "severity": "warning",
                    "code": "duplicate_user_agent_group",
                    "message": f"Duplicate group for User-agent '{ua}' (first seen at line {seen_agents[key]}); rules will be merged",
                })
            else:
                seen_agents[key] = group["start_line"]

        delay = group["crawl_delay"]
        if delay is not None:
            if delay < 0:
                errors.append({"line": group["start_line"], "severity": "error", "code": "negative_crawl_delay", "message": f"Negative Crawl-delay ({delay}) for '{ua_label}'"})
            elif delay > 60:
                warnings.append({"line": group["start_line"], "severity": "warning", "code": "high_crawl_delay", "message": f"Very high Crawl-delay ({delay}s) for '{ua_label}'"})

        by_pattern: dict[str, set[str]] = defaultdict(set)
        has_root_disallow = False
        has_allow = False
        for rule in group["rules"]:
            pat = rule["normalized"]
            rtype = rule["type"]
            if pat:
                if "$" in pat[:-1]:
                    warnings.append({"line": rule["line"], "severity": "warning", "code": "mid_pattern_dollar", "message": f"'$' anchor appears before end of pattern '{pat}'"})
                if "**" in pat:
                    warnings.append({"line": rule["line"], "severity": "warning", "code": "redundant_wildcard", "message": f"Consecutive wildcards '**' in pattern '{pat}'"})
                by_pattern[pat].add(rtype)
            if rtype == "disallow" and pat == "/":
                has_root_disallow = True
            if rtype == "allow" and pat:
                has_allow = True

        for pat, types in sorted(by_pattern.items()):
            if "allow" in types and "disallow" in types:
                warnings.append({
                    "line": group["start_line"],
                    "severity": "warning",
                    "code": "conflicting_rule",
                    "message": f"Conflicting Allow and Disallow for '{pat}' in group '{ua_label}' (Allow wins tie)",
                })

        if has_root_disallow and not has_allow and any(u == "*" for u in group["user_agents"]):
            warnings.append({
                "line": group["start_line"],
                "severity": "warning",
                "code": "blocks_all_crawlers",
                "message": "Wildcard group blocks all crawling with 'Disallow: /' and no Allow exceptions",
            })

    for sm in parsed["sitemaps"]:
        sm_url = sm["url"]
        split = urlsplit(sm_url)
        if split.scheme not in ("http", "https") or not split.netloc:
            errors.append({"line": sm["line"], "severity": "error", "code": "invalid_sitemap_url", "message": f"Sitemap must be an absolute http(s) URL: '{sm_url}'"})

    score = max(0, 100 - len(errors) * 20 - len(warnings) * 5)
    verdict = "invalid" if errors else "warning" if warnings else "valid"

    return {
        "verdict": verdict,
        "score": score,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "group_count": parsed["group_count"],
        "sitemap_count": len(parsed["sitemaps"]),
    }


def _match_user_agent_token(group_ua: str, query_ua: str) -> int:
    """Return match length if group_ua matches query_ua per RFC 9309, else -1."""
    g = group_ua.strip().lower()
    q = query_ua.strip().lower()
    if g == "*":
        return 0
    if not g or not q:
        return -1
    if g in q:
        return len(g)
    return -1


def _select_effective_rules(groups: list[dict[str, Any]], user_agent: str) -> tuple[str | None, list[dict[str, Any]], float | None]:
    """Select the highest-precedence merged group rules for a user-agent."""
    best_score = -1
    matched_tokens: list[str] = []
    matched_groups: list[dict[str, Any]] = []

    for group in groups:
        group_best = -1
        best_tok = ""
        for ua in group["user_agents"]:
            score = _match_user_agent_token(ua, user_agent)
            if score > group_best:
                group_best = score
                best_tok = ua
        if group_best < 0:
            continue
        if group_best > best_score:
            best_score = group_best
            matched_tokens = [best_tok]
            matched_groups = [group]
        elif group_best == best_score:
            if best_tok not in matched_tokens:
                matched_tokens.append(best_tok)
            matched_groups.append(group)

    if not matched_groups:
        return None, [], None

    merged_rules: list[dict[str, Any]] = []
    crawl_delay: float | None = None
    for grp in matched_groups:
        merged_rules.extend(grp["rules"])
        if crawl_delay is None and grp["crawl_delay"] is not None:
            crawl_delay = grp["crawl_delay"]
    return ", ".join(matched_tokens), merged_rules, crawl_delay


def simulate_crawl(content: str, url: str, user_agent: str = "*") -> dict[str, Any]:
    """Simulate crawl decision for a URL/path and user-agent under RFC 9309."""
    parsed = parse_robots_txt(content)
    norm_path = _normalize_path(url)
    matched_group, rules, crawl_delay = _select_effective_rules(parsed["groups"], user_agent)

    if matched_group is None:
        return {
            "url": url,
            "normalized_path": norm_path,
            "user_agent": user_agent,
            "allowed": True,
            "matched_group": None,
            "matched_rule": None,
            "crawl_delay": None,
            "reason": "no_matching_group_default_allow",
            "evaluated_matches": [],
        }

    candidates: list[dict[str, Any]] = []
    for rule in rules:
        pat = rule["normalized"]
        if not pat:
            continue
        regex = _compile_pattern(pat)
        if regex.search(norm_path):
            candidates.append({
                "type": rule["type"],
                "pattern": rule["pattern"],
                "normalized": pat,
                "length": _pattern_length(pat),
                "line": rule["line"],
            })

    if not candidates:
        return {
            "url": url,
            "normalized_path": norm_path,
            "user_agent": user_agent,
            "allowed": True,
            "matched_group": matched_group,
            "matched_rule": None,
            "crawl_delay": crawl_delay,
            "reason": "no_matching_rule_default_allow",
            "evaluated_matches": [],
        }

    # Longest match wins; Allow (1) beats Disallow (0) on exact tie.
    candidates.sort(key=lambda c: (-c["length"], 0 if c["type"] == "allow" else 1, c["line"]))
    winner = candidates[0]
    allowed = winner["type"] == "allow"
    return {
        "url": url,
        "normalized_path": norm_path,
        "user_agent": user_agent,
        "allowed": allowed,
        "matched_group": matched_group,
        "matched_rule": winner,
        "crawl_delay": crawl_delay,
        "reason": "matched_allow_rule" if allowed else "matched_disallow_rule",
        "evaluated_matches": candidates,
    }


def batch_simulate_urls(
    content: str,
    urls: list[str],
    user_agents: list[str] | None = None,
) -> dict[str, Any]:
    """Batch-simulate crawl decisions for multiple URLs and user-agents."""
    if not isinstance(urls, list):
        raise ValueError("urls must be a list of strings")
    agents = user_agents if user_agents else ["*"]
    if not isinstance(agents, list) or not agents:
        raise ValueError("user_agents must be a non-empty list of strings")

    matrix: list[dict[str, Any]] = []
    per_agent: dict[str, dict[str, Any]] = {}
    total_allowed = 0
    total_disallowed = 0

    for ua in agents:
        ua_str = str(ua)
        allowed_urls: list[str] = []
        blocked_urls: list[str] = []
        for raw_url in urls:
            url_str = str(raw_url)
            decision = simulate_crawl(content, url_str, ua_str)
            matrix.append({
                "user_agent": ua_str,
                "url": url_str,
                "normalized_path": decision["normalized_path"],
                "allowed": decision["allowed"],
                "matched_rule": decision["matched_rule"]["pattern"] if decision["matched_rule"] else None,
                "matched_group": decision["matched_group"],
            })
            if decision["allowed"]:
                allowed_urls.append(url_str)
                total_allowed += 1
            else:
                blocked_urls.append(url_str)
                total_disallowed += 1
        per_agent[ua_str] = {
            "allowed_count": len(allowed_urls),
            "disallowed_count": len(blocked_urls),
            "blocked_urls": blocked_urls,
        }

    return {
        "url_count": len(urls),
        "agent_count": len(agents),
        "total_checks": len(matrix),
        "allowed_count": total_allowed,
        "disallowed_count": total_disallowed,
        "per_agent": per_agent,
        "results": matrix,
    }


def _clean_rule_list(items: Any) -> list[str]:
    """Deduplicate and normalize a list of rule paths."""
    if not items:
        return []
    if not isinstance(items, list):
        raise ValueError("allow/disallow entries must be lists of strings")
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in items:
        s = str(raw).strip()
        if not s:
            continue
        if not s.startswith("/") and not s.startswith("*"):
            s = f"/{s}"
        if s not in seen:
            seen.add(s)
            cleaned.append(s)
    return cleaned


def generate_robots_txt(
    groups: list[dict[str, Any]],
    sitemaps: list[str] | None = None,
    comment_header: str | None = None,
) -> dict[str, Any]:
    """Generate clean RFC 9309-compliant robots.txt text from structured policy groups."""
    if not isinstance(groups, list) or not groups:
        raise ValueError("groups must be a non-empty list of objects")

    blocks: list[str] = []
    if comment_header:
        header_lines = [f"# {ln.strip()}" for ln in str(comment_header).splitlines() if ln.strip()]
        if header_lines:
            blocks.append("\n".join(header_lines))

    for idx, grp in enumerate(groups):
        if not isinstance(grp, dict):
            raise ValueError(f"group[{idx}] must be an object")
        ua_raw = grp.get("user_agents") or grp.get("user_agent") or ["*"]
        if isinstance(ua_raw, str):
            ua_list = [ua_raw.strip()]
        elif isinstance(ua_raw, list):
            ua_list = [str(u).strip() for u in ua_raw if str(u).strip()]
        else:
            raise ValueError(f"group[{idx}] user_agents must be a string or list")
        if not ua_list:
            raise ValueError(f"group[{idx}] must specify at least one user-agent")

        lines = [f"User-agent: {ua}" for ua in ua_list]
        for path in _clean_rule_list(grp.get("allow")):
            lines.append(f"Allow: {path}")
        disallow_list = _clean_rule_list(grp.get("disallow"))
        if disallow_list:
            for path in disallow_list:
                lines.append(f"Disallow: {path}")
        elif not grp.get("allow"):
            lines.append("Disallow:")
        if grp.get("crawl_delay") is not None:
            delay = float(grp["crawl_delay"])
            if delay < 0:
                raise ValueError(f"group[{idx}] crawl_delay must be non-negative")
            formatted_delay = str(int(delay)) if delay.is_integer() else str(delay)
            lines.append(f"Crawl-delay: {formatted_delay}")
        blocks.append("\n".join(lines))

    if sitemaps:
        sm_lines = [f"Sitemap: {str(s).strip()}" for s in sitemaps if str(s).strip()]
        if sm_lines:
            blocks.append("\n".join(sm_lines))

    rendered = "\n\n".join(blocks) + "\n"
    validation = validate_robots_txt(rendered)
    return {
        "robots_txt": rendered,
        "byte_size": len(rendered.encode("utf-8")),
        "validation": validation,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_robots_txt":
            res = parse_robots_txt(args["content"])
        elif tool_name == "validate_robots_txt":
            res = validate_robots_txt(args["content"])
        elif tool_name == "simulate_crawl":
            res = simulate_crawl(
                args["content"],
                args["url"],
                user_agent=str(args.get("user_agent", "*")),
            )
        elif tool_name == "batch_simulate_urls":
            res = batch_simulate_urls(
                args["content"],
                args["urls"],
                user_agents=args.get("user_agents"),
            )
        elif tool_name == "generate_robots_txt":
            res = generate_robots_txt(
                args["groups"],
                sitemaps=args.get("sitemaps"),
                comment_header=args.get("comment_header"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 9309 robots.txt parser and crawl simulator")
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
