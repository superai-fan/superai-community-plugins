"""Offline XML sitemap, HTML anchor link, robots.txt, and redirect-chain auditor."""

from __future__ import annotations

import argparse
from collections import Counter, deque
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-sitemap-link-audit"

UNSAFE_XML_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
UNSAFE_SCHEMES = frozenset({"javascript", "vbscript", "data"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_sitemap",
        "description": "Parse an XML <urlset> or <sitemapindex> document safely.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string", "description": "Raw sitemap XML content."},
            },
            "required": ["xml"],
        },
    },
    {
        "name": "audit_html_links",
        "description": "Audit HTML anchor links for broken, duplicate, fragment, non-HTTPS, and unsafe links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "base_url": {"type": "string", "default": "https://example.com"},
                "status_map": {"type": "object", "description": "Optional offline map of URL -> HTTP status code."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "check_robots_rules",
        "description": "Evaluate URL paths against robots.txt rules with wildcard and longest-match precedence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "robots_txt": {"type": "string"},
                "paths": {"type": "array", "items": {"type": "string"}},
                "user_agent": {"type": "string", "default": "*"},
            },
            "required": ["robots_txt", "paths"],
        },
    },
    {
        "name": "analyze_redirect_chains",
        "description": "Trace redirect chains to find loops, long chains, and HTTPS downgrades.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "redirects": {"type": "object", "description": "Mapping of source URL -> target URL."},
                "max_hops": {"type": "integer", "default": 2, "minimum": 1},
            },
            "required": ["redirects"],
        },
    },
    {
        "name": "compute_crawl_depth",
        "description": "Compute BFS crawl-depth distribution from a root URL over an adjacency map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root_url": {"type": "string"},
                "adjacency": {"type": "object", "description": "Mapping of URL -> list of outgoing URLs."},
            },
            "required": ["root_url", "adjacency"],
        },
    },
]


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_sitemap(xml_text: str) -> dict[str, Any]:
    if not xml_text.strip():
        raise ValueError("Sitemap XML is empty.")
    if UNSAFE_XML_RE.search(xml_text):
        raise ValueError("Unsafe XML DOCTYPE or ENTITY declaration rejected.")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid sitemap XML: {exc}") from exc

    kind = _strip_ns(root.tag).lower()
    if kind == "urlset":
        urls: list[dict[str, str]] = []
        seen: set[str] = set()
        duplicates: list[str] = []
        non_https: list[str] = []
        for elem in root:
            if _strip_ns(elem.tag).lower() != "url":
                continue
            entry: dict[str, str] = {}
            for child in elem:
                key = _strip_ns(child.tag).lower()
                if child.text and child.text.strip():
                    entry[key] = child.text.strip()
            loc = entry.get("loc", "")
            if not loc:
                continue
            if loc in seen:
                duplicates.append(loc)
            seen.add(loc)
            if urlparse(loc).scheme.lower() == "http":
                non_https.append(loc)
            urls.append(entry)
        return {
            "kind": "urlset",
            "count": len(urls),
            "unique_count": len(seen),
            "duplicates": duplicates,
            "non_https": non_https,
            "urls": urls,
        }
    if kind == "sitemapindex":
        sitemaps: list[dict[str, str]] = []
        for elem in root:
            if _strip_ns(elem.tag).lower() != "sitemap":
                continue
            entry = {
                _strip_ns(c.tag).lower(): c.text.strip()
                for c in elem
                if c.text and c.text.strip()
            }
            if "loc" in entry:
                sitemaps.append(entry)
        return {"kind": "sitemapindex", "count": len(sitemaps), "sitemaps": sitemaps}
    raise ValueError(f"Unsupported sitemap root tag: <{kind}>")


class _LinkAuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[str] = []
        self.targets: set[str] = set()

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        attrs = {k.lower(): (v if v is not None else "") for k, v in attrs_list}
        if attrs.get("id"):
            self.targets.add(attrs["id"].strip())
        if tag.lower() == "a":
            if attrs.get("name"):
                self.targets.add(attrs["name"].strip())
            if any(k.lower() == "href" for k, _ in attrs_list):
                self.anchors.append(attrs.get("href", "").strip())


def audit_html_links(
    raw_html: str,
    base_url: str = "https://example.com",
    status_map: dict[str, int] | None = None,
) -> dict[str, Any]:
    parser = _LinkAuditParser()
    parser.feed(raw_html)
    parser.close()

    base_host = (urlparse(base_url).hostname or "").lower()
    statuses = status_map if isinstance(status_map, dict) else {}

    internal: list[str] = []
    external: list[str] = []
    non_https: list[str] = []
    fragment_only: list[str] = []
    missing_fragments: list[str] = []
    empty_href_count = 0
    unsafe_links: list[str] = []
    broken: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()

    for href in parser.anchors:
        if not href:
            empty_href_count += 1
            continue
        if href.startswith("#"):
            fragment_only.append(href)
            frag = href[1:]
            if frag and frag not in parser.targets:
                missing_fragments.append(href)
            continue
        raw_scheme = urlparse(href).scheme.lower()
        if raw_scheme in UNSAFE_SCHEMES:
            unsafe_links.append(href)
            continue
        resolved = urljoin(base_url, href)
        parsed = urlparse(resolved)
        if parsed.scheme.lower() in {"mailto", "tel"}:
            continue
        counts[resolved] += 1
        host = (parsed.hostname or "").lower()
        if host == base_host:
            internal.append(resolved)
        else:
            external.append(resolved)
        if parsed.scheme.lower() == "http":
            non_https.append(resolved)
        if resolved in statuses:
            code = int(statuses[resolved])
            if code >= 400:
                broken.append({"url": resolved, "status": code})

    duplicates = sorted(url for url, c in counts.items() if c > 1)
    return {
        "total_links": len(parser.anchors),
        "internal_count": len(internal),
        "external_count": len(external),
        "duplicates": duplicates,
        "non_https": sorted(set(non_https)),
        "fragment_only": fragment_only,
        "missing_fragments": sorted(set(missing_fragments)),
        "empty_href_count": empty_href_count,
        "unsafe_links": unsafe_links,
        "broken_links": broken,
    }


def _robots_pattern_to_regex(pattern: str) -> re.Pattern[str]:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    escaped = re.escape(body).replace(r"\*", ".*")
    return re.compile("^" + escaped + ("$" if anchored else ""))


def check_robots_rules(robots_txt: str, paths: list[str], user_agent: str = "*") -> dict[str, Any]:
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    current_agents: list[str] = []
    current_rules: list[tuple[str, str]] = []
    sitemaps: list[str] = []

    for raw_line in robots_txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, value = (part.strip() for part in line.split(":", 1))
        key = field.lower()
        if key == "sitemap":
            if value:
                sitemaps.append(value)
        elif key == "user-agent":
            if current_rules:
                groups.append((current_agents, current_rules))
                current_agents = []
                current_rules = []
            current_agents.append(value.lower())
        elif key in {"allow", "disallow"} and current_agents:
            if value:
                current_rules.append((key, value))
    if current_agents:
        groups.append((current_agents, current_rules))

    target_ua = user_agent.lower().strip() or "*"
    exact_rules: list[tuple[str, str]] = []
    wildcard_rules: list[tuple[str, str]] = []
    for agents, rules in groups:
        if any(a != "*" and target_ua.startswith(a) for a in agents):
            exact_rules.extend(rules)
        elif "*" in agents:
            wildcard_rules.extend(rules)
    active_rules = exact_rules if exact_rules else wildcard_rules

    decisions: list[dict[str, Any]] = []
    for path in paths:
        best_len = -1
        best_action = "allow"
        best_rule = ""
        for action, pattern in active_rules:
            if _robots_pattern_to_regex(pattern).match(path):
                length = len(pattern)
                if length > best_len or (length == best_len and action == "allow"):
                    best_len = length
                    best_action = action
                    best_rule = pattern
        decisions.append({
            "path": path,
            "allowed": best_action == "allow",
            "matched_rule": f"{best_action}: {best_rule}" if best_rule else "",
        })
    return {"user_agent": user_agent, "sitemaps": sitemaps, "decisions": decisions}


def analyze_redirect_chains(redirects: dict[str, str], max_hops: int = 2) -> dict[str, Any]:
    chains: list[dict[str, Any]] = []
    loops: list[list[str]] = []
    long_chains: list[list[str]] = []
    downgrades: list[dict[str, str]] = []
    seen_downgrades: set[tuple[str, str]] = set()

    for start in sorted(redirects):
        chain = [start]
        seen = {start}
        cur = start
        is_loop = False
        while cur in redirects:
            nxt = redirects[cur]
            if urlparse(cur).scheme.lower() == "https" and urlparse(nxt).scheme.lower() == "http":
                edge = (cur, nxt)
                if edge not in seen_downgrades:
                    seen_downgrades.add(edge)
                    downgrades.append({"from": cur, "to": nxt})
            chain.append(nxt)
            if nxt in seen:
                is_loop = True
                break
            seen.add(nxt)
            cur = nxt
        hops = len(chain) - 1
        chains.append({"start": start, "final": chain[-1], "hops": hops, "loop": is_loop, "chain": chain})
        if is_loop:
            loops.append(chain)
        elif hops > max_hops:
            long_chains.append(chain)

    return {
        "total_sources": len(redirects),
        "chains": chains,
        "loops": loops,
        "long_chains": long_chains,
        "https_downgrades": downgrades,
    }


def compute_crawl_depth(root_url: str, adjacency: dict[str, list[str]]) -> dict[str, Any]:
    depths: dict[str, int] = {root_url: 0}
    queue: deque[str] = deque([root_url])
    all_nodes: set[str] = {root_url} | set(adjacency.keys())
    for targets in adjacency.values():
        if isinstance(targets, list):
            all_nodes.update(str(t) for t in targets)

    while queue:
        node = queue.popleft()
        cur_d = depths[node]
        for nxt in adjacency.get(node, []):
            if nxt not in depths:
                depths[nxt] = cur_d + 1
                queue.append(nxt)

    hist: Counter[int] = Counter(depths.values())
    unreachable = sorted(all_nodes - set(depths.keys()))
    return {
        "root_url": root_url,
        "reachable_count": len(depths),
        "max_depth": max(depths.values()) if depths else 0,
        "depth_histogram": {str(k): hist[k] for k in sorted(hist)},
        "unreachable": unreachable,
        "depths": depths,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "parse_sitemap":
            xml_text = args.get("xml")
            if not isinstance(xml_text, str):
                return {"ok": False, "error": "Argument 'xml' must be a string."}
            return {"ok": True, "result": parse_sitemap(xml_text)}
        if tool_name == "audit_html_links":
            raw_html = args.get("html")
            if not isinstance(raw_html, str):
                return {"ok": False, "error": "Argument 'html' must be a string."}
            return {
                "ok": True,
                "result": audit_html_links(
                    raw_html,
                    base_url=str(args.get("base_url", "https://example.com")),
                    status_map=args.get("status_map"),
                ),
            }
        if tool_name == "check_robots_rules":
            robots_txt = args.get("robots_txt")
            paths = args.get("paths")
            if not isinstance(robots_txt, str) or not isinstance(paths, list):
                return {"ok": False, "error": "Arguments 'robots_txt' (str) and 'paths' (list) are required."}
            return {
                "ok": True,
                "result": check_robots_rules(
                    robots_txt,
                    [str(p) for p in paths],
                    user_agent=str(args.get("user_agent", "*")),
                ),
            }
        if tool_name == "analyze_redirect_chains":
            redirects = args.get("redirects")
            if not isinstance(redirects, dict):
                return {"ok": False, "error": "Argument 'redirects' must be a dict."}
            return {
                "ok": True,
                "result": analyze_redirect_chains(
                    {str(k): str(v) for k, v in redirects.items()},
                    max_hops=max(1, int(args.get("max_hops", 2))),
                ),
            }
        if tool_name == "compute_crawl_depth":
            root_url = args.get("root_url")
            adjacency = args.get("adjacency")
            if not isinstance(root_url, str) or not isinstance(adjacency, dict):
                return {"ok": False, "error": "Arguments 'root_url' (str) and 'adjacency' (dict) are required."}
            return {"ok": True, "result": compute_crawl_depth(root_url, adjacency)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sitemap Link Audit MCP tool")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 1
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
