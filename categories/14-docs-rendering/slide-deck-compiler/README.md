# Markdown Slide Deck Compiler / Markdown 演示文稿编译器

**Plugin ID:** `superai-slide-deck-compiler`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library compiler that parses Markdown presentations separated by `---` (with YAML-like frontmatter, speaker notes, fenced code blocks, tables, and `|||` two-column layouts) into zero-CDN self-contained HTML5 slide decks with keyboard navigation, print styles, density linting, and bilingual talk-time estimation.

纯 Python 3.12 标准库实现的 Markdown 演示文稿工具，支持解析前置元数据、`---` 分页、演讲者备注（`Note:` / `:::notes`）、双栏布局（`|||`）、代码块与表格，渲染零外链独立 HTML 幻灯片，并提供内容密度检查与中英文演讲时长估算。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_deck` | Parse frontmatter, slides, speaker notes, two-column splits, and layout types. | 解析前置元数据、分页、演讲备注、双栏结构及页面类型。 |
| `build_html_deck` | Render a zero-CDN self-contained HTML5 slide deck with themes and keyboard nav. | 渲染零外链独立 HTML5 演示文稿，内置多套主题、键盘翻页与打印样式。 |
| `lint_deck_density` | Audit slides for overload, long bullets, missing titles/notes, and column balance. | 检查单页字数/要点过载、缺少标题/备注与双栏失衡，给出质量评分。 |
| `estimate_talk_time` | Estimate per-slide and total speaking duration for CJK + English content. | 结合中文字速、英文词速与代码/表格停顿时间估算每页与总演讲时长。 |

## CLI Usage / 命令行用法

```bash
python -m src.slide_deck_compiler --list-tools

python -m src.slide_deck_compiler --tool parse_deck --args '{"markdown":"---\ntitle: Demo\n---\n# Hello\nWorld"}'

python -m src.slide_deck_compiler --tool estimate_talk_time --args '{"markdown":"# Slide 1\n- Key point\nNote: Explain the architecture.","target_minutes":10}'
```

## Testing / 测试

```bash
python -m pytest -q
```
