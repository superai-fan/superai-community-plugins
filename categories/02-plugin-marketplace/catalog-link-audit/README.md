# Catalog Link Hygiene Auditor / 注册表链接与域名规范审计器

Pure-Python 3.12 stdlib offline registry URL hygiene auditor enforcing HTTPS, domain allowlists, canonical slug paths, and duplicate detection.
纯 Python 3.12 标准库离线插件注册表链接卫生审计插件，支持 HTTPS 校验、域名白名单、规范路径核验与重复链接检测。

- Homepage: <https://superai.fan/plugins/catalog-link-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Registry URL Hygiene**: Validate `homepage`, `docs_url`, and `repo_url` for HTTPS enforcement, allowed domains, query bloat, and embedded userinfo `@`.
  **链接卫生审计**：校验协议安全、允许域名、冗余参数与凭据伪造符号。
- **Canonical Homepage Paths**: Confirm every plugin's homepage matches the expected `<base_prefix>/<slug>` pattern.
  **规范路径核验**：确保主页地址严格匹配规范前缀与插件标识。
- **Duplicate & Domain Inventory**: Catch shared duplicate homepages across distinct plugins and aggregate domain/scheme counts.
  **重复检测与域名盘点**：定位重复主页并汇总域名分布。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_registry_urls` | Validate catalog URLs for HTTPS, allowlists, userinfo, and query bloat. |
| `check_canonical_homepage_paths` | Verify homepage URLs match `<expected_prefix>/<slug>`. |
| `detect_duplicate_urls` | Find duplicate homepage/docs URLs shared across plugins. |
| `summarize_domain_inventory` | Aggregate scheme and domain counts across catalog URLs. |
| `render_link_audit_report` | Render a Markdown link-hygiene audit report. |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_link_audit --list-tools
python -m src.catalog_link_audit --tool audit_registry_urls --args '{"catalog": [{"slug": "demo", "homepage": "https://example.com/plugins/demo"}], "allowed_domains": ["example.com"]}'
```

## Python API Example / Python 调用示例

```python
from src.catalog_link_audit import handle_tool

cat = [{"slug": "demo", "homepage": "https://example.com/plugins/demo"}]
out = handle_tool("check_canonical_homepage_paths", {"catalog": cat, "expected_prefix": "https://example.com/plugins"})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
