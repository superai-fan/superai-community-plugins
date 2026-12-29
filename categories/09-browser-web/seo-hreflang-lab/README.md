# International SEO Hreflang Lab / 多语言 SEO Hreflang 实验室

Pure-Python 3.12 stdlib international SEO `hreflang` cluster auditor and XML sitemap alternate generator.
纯 Python 3.12 标准库多语言 SEO `hreflang` 互指矩阵校验与 XML 站点地图生成插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **BCP 47 Tag Validation**: Validates ISO 639-1 languages, optional ISO 15924 scripts (`zh-Hans`), ISO 3166-1 regions (`en-US`), and `x-default`.
  **BCP 47 标签校验**：检查语言、文字脚本与地区组合以及 `x-default` 兜底标记。
- **Reciprocal Cluster Verification**: Checks entire multi-page alternate clusters for missing return tags, language-code mismatches, missing self-references, and duplicate tags.
  **双向互指集群校验**：扫描多语言页面矩阵，检测缺失回指、语言代码冲突、缺失自引用与重复标签。
- **HTML Extraction**: Extracts `<link rel="alternate" hreflang="...">` declarations from raw HTML safely using stdlib `html.parser`.
  **HTML 提取**：通过标准库 `html.parser` 提取页面中的多语言 `hreflang` 标签。
- **XML Sitemap & HTML Output**: Generates valid `<urlset>` XML sitemap blocks with `xhtml:link` alternates as well as `<link>` HTML tags.
  **XML 站点地图生成**：生成包含 `xhtml:link` 多语言节点的高可读 XML Sitemap 及 HTML 标签。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_bcp47_tag` | Validate and normalize an `hreflang` language/script/region code. |
| `extract_hreflang_from_html` | Extract `<link rel="alternate" hreflang="...">` tags from raw HTML. |
| `audit_hreflang_cluster` | Audit a multi-page cluster map for self-refs, `x-default`, duplicates, and reciprocal pairs. |
| `generate_sitemap_hreflang_xml` | Generate an XML sitemap `<urlset>` block with `xhtml:link` alternate entries. |
| `generate_html_hreflang_tags` | Generate HTML `<link rel="alternate" hreflang="...">` tags for a page group. |

## CLI Usage / 命令行用法

```bash
python -m src.seo_hreflang_lab --list-tools
python -m src.seo_hreflang_lab --tool validate_bcp47_tag --args '{"tag": "zh-Hans-CN"}'
```

## Python API Example / Python 调用示例

```python
from src.seo_hreflang_lab import handle_tool

out = handle_tool("generate_sitemap_hreflang_xml", {"alternates": [{"lang": "en", "url": "https://example.com/en"}, {"lang": "zh-Hans", "url": "https://example.com/zh"}]})
print(out["ok"], "<xhtml:link" in out["result"]["xml"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
