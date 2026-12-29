# Sitemap Link Audit / 站点地图与链接体检

Zero-network pure-Python 3.12 stdlib XML sitemap and HTML anchor link auditor featuring robots.txt rule matching, redirect-chain loop detection, and BFS crawl-depth summaries.

零网络纯 Python 3.12 标准库 XML 站点地图与 HTML 链接审计工具，支持 robots.txt 规则匹配、重定向环路检测及 BFS 抓取深度统计。

## Features / 核心特性

- **Safe XML Sitemap Parsing**: Supports both `<urlset>` and `<sitemapindex>` documents while rejecting `DOCTYPE`/`ENTITY` declarations.
- **HTML Anchor Link Audit**: Resolves relative links against `base_url` and flags broken links (via offline status map), duplicate URLs, missing in-page `#fragment` targets, non-HTTPS URLs, empty `href`, and unsafe schemes.
- **robots.txt Rule Matcher**: Evaluates `User-agent`, `Allow`, and `Disallow` rules with `*` wildcards, `$` end anchors, and longest-match precedence.
- **Redirect Chains & Crawl Depth**: Traces multi-hop redirects, detects loops and HTTPS downgrades, and computes BFS shortest-path depth distribution from a root URL.

## Tool Specs (MCP / SuperAI)

| Tool Name | Description |
| --- | --- |
| `parse_sitemap` | Parse XML `<urlset>` or `<sitemapindex>` into structured entries and stats. |
| `audit_html_links` | Audit HTML anchors for broken, duplicate, fragment, non-HTTPS, and unsafe links. |
| `check_robots_rules` | Match URL paths against `robots.txt` rules with wildcard and precedence logic. |
| `analyze_redirect_chains` | Trace redirect chains for loops, multi-hop warnings, and HTTPS downgrades. |
| `compute_crawl_depth` | Summarize BFS crawl-depth distribution and unreachable URLs from a link graph. |

## CLI Usage / 命令行用法

```bash
python -m src.sitemap_link_audit --list-tools
python -m src.sitemap_link_audit --tool check_robots_rules --args '{"robots_txt":"User-agent: *\nDisallow: /admin/","paths":["/","/admin/panel"]}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "audit_html_links",
    {"html": "<a href='http://example.com'>Old</a><a href='#missing'>Jump</a>", "base_url": "https://example.com"},
)
assert res["ok"] is True
assert len(res["result"]["non_https"]) == 1
```

## Links & License

- Homepage: https://superai.fan/plugins/sitemap-link-audit
- Community: https://github.com/superai-fan
- License: MIT
