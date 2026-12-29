# Schema.org Structured Data Auditor / 结构化数据审计器

Pure-Python 3.12 stdlib extractor and validator for JSON-LD, OpenGraph, and Twitter meta tags.
纯 Python 3.12 标准库 JSON-LD、OpenGraph 与 Twitter 元标签提取及校验插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Safe HTML Extraction**: Uses stdlib `html.parser` to extract JSON-LD blocks (including `@graph`), OpenGraph, Twitter Card, title, canonical, description, and robots meta tags.
  **安全 HTML 解析**：基于标准库 `html.parser` 提取 JSON-LD（支持 `@graph`）、OpenGraph、Twitter 卡片、标题、规范链接与描述标签。
- **Rich-Result Schema Validation**: Validates required and recommended properties plus nested structures for `Article`, `Product`, `FAQPage`, `Organization`, `BreadcrumbList`, and `SoftwareApplication`.
  **富摘要 Schema 校验**：校验 `Article`、`Product`、`FAQPage`、`Organization`、`BreadcrumbList` 与 `SoftwareApplication` 的必填/推荐属性及嵌套结构。
- **Social & SEO Meta Audit**: Checks title/description lengths, canonical URL validity, duplicate tags, `noindex` warnings, and social card completeness.
  **社交与 SEO 元标签审计**：检测标题与描述长度、规范链接有效性、重复标签、`noindex` 警示与社交卡片完整度。
- **Readiness Scoring & Generation**: Computes a 0-100 SEO rich-result readiness score and generates clean JSON-LD snippets.
  **就绪度评分与生成**：输出 0-100 富摘要就绪度评分并生成标准 JSON-LD 代码片段。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_structured_data` | Extract JSON-LD blocks, parse errors, and meta tags from raw HTML. |
| `validate_json_ld` | Validate JSON-LD objects against rich-result property rules. |
| `audit_social_meta` | Audit OpenGraph, Twitter Card, title, description, canonical, and robots meta tags. |
| `audit_html_seo` | Run full end-to-end structured data audit and compute readiness score. |
| `generate_json_ld` | Generate a validated JSON-LD object and script block for a supported schema type. |

## CLI Usage / 命令行用法

```bash
python -m src.schema_org_auditor --list-tools
python -m src.schema_org_auditor --tool audit_html_seo --args '{"html": "<html><head><title>Demo</title></head></html>"}'
```

## Python API Example / Python 调用示例

```python
from src.schema_org_auditor import handle_tool

out = handle_tool("audit_html_seo", {"html": "<html><head><title>Example Page Title</title></head></html>"})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
