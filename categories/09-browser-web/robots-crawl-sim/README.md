# Robots.txt Crawl Simulator / Robots 抓取规则模拟器

Pure-Python 3.12 stdlib RFC 9309 `robots.txt` parser, validator, simulator, and generator.
纯 Python 3.12 标准库 RFC 9309 `robots.txt` 解析、校验、抓取模拟与生成插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 9309 Parsing**: Groups consecutive `User-agent` directives, strips comments and BOM, extracts `Allow`, `Disallow`, `Sitemap`, and `Crawl-delay`.
  **RFC 9309 解析**：合并连续 `User-agent` 分组，剥离注释与 BOM，提取 `Allow`、`Disallow`、`Sitemap` 与 `Crawl-delay`。
- **Rule Validation**: Flags orphan rules, unknown directives, conflicting `Allow`/`Disallow` patterns, invalid sitemaps, malformed crawl delays, and file-size warnings.
  **规则校验**：检测孤立规则、未知指令、冲突的 `Allow`/`Disallow`、非法 Sitemap、异常延迟及体积警告。
- **Crawl Simulation**: Matches specific user-agents over `*`, evaluates longest-match precedence with `*` and `$` wildcards, and resolves ties in favor of `Allow`.
  **抓取模拟**：优先匹配具体 UA，执行含 `*` 与 `$` 通配符的最长匹配规则，并在等长冲突时优先 `Allow`。
- **Batch Testing & Generation**: Tests URL matrices across multiple bots and renders clean, normalized `robots.txt` files.
  **批量测试与生成**：支持多爬虫批量 URL 检测并生成整洁合规的 `robots.txt`。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_robots_txt` | Parse `robots.txt` into structured groups, sitemaps, and diagnostics. |
| `validate_robots_txt` | Validate syntax, conflicting rules, sitemap URLs, and crawl delays. |
| `simulate_crawl` | Simulate whether a single URL/path is allowed for a given user-agent. |
| `batch_simulate_urls` | Batch-test URL sets against one or more user-agents. |
| `generate_robots_txt` | Generate a clean RFC 9309 `robots.txt` from structured policy groups. |

## CLI Usage / 命令行用法

```bash
python -m src.robots_crawl_sim --list-tools
python -m src.robots_crawl_sim --tool simulate_crawl --args '{"content": "User-agent: *\nDisallow: /admin/\n", "url": "/admin/panel", "user_agent": "ExampleBot"}'
```

## Python API Example / Python 调用示例

```python
from src.robots_crawl_sim import handle_tool

out = handle_tool("simulate_crawl", {"content": "User-agent: *\nDisallow: /private/\n", "url": "/public/page"})
print(out["ok"], out["result"]["allowed"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
