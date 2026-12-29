# Design Token JSON to Bilingual Spec Docs (`theme-token-docs`)

设计令牌 JSON 转双语视觉文档生成器 — Pure Python 3.12 stdlib MCP plugin compiling W3C DTCG token trees into categorized bilingual Markdown specs and zero-CDN HTML visual documentation with live swatch, spacing, radius, and shadow previews.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `parse_dtcg_tokens` | Flatten W3C DTCG JSON and resolve `{alias}` references / 展开 DTCG 令牌树并解析别名引用 |
| `render_token_markdown` | Generate categorized bilingual Markdown token tables / 生成分类双语 Markdown 令牌规范表 |
| `render_token_html` | Generate standalone zero-CDN HTML visual preview docs / 生成零 CDN HTML 视觉预览文档 |
| `audit_token_docs_coverage` | Check `$description`, `$type`, and broken alias coverage / 审计文档描述、类型与断链别名覆盖率 |

## CLI Usage / 命令行用法

```bash
python -m src.theme_token_docs --list-tools
python -m src.theme_token_docs --tool parse_dtcg_tokens --args '{"tokens": {"color": {"$type": "color", "brand": {"$value": "#4f46e5"}}}}'
python -m src.theme_token_docs --tool render_token_markdown --args '{"tokens": {"color": {"$type": "color", "brand": {"$value": "#4f46e5"}}}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
