# GFM Table-of-Contents Generator & Checker / GFM 文档目录自动生成与一致性校验器

**Plugin ID:** `superai-md-toc-injector`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library Table of Contents generator and drift checker for GFM Markdown documents: extracts headings while ignoring fenced code blocks and YAML frontmatter, generates CJK-safe GFM slugs with duplicate disambiguation (`-1`, `-2`), detects stale/out-of-sync `<!-- TOC -->` marker blocks, and cleanly injects or replaces TOC sections.

纯 Python 3.12 标准库实现的 GFM Markdown 目录生成与一致性校验工具，跳过代码块与前置元数据提取标题，生成兼容中英文与重复消歧的 GFM 锚点，检测已有 `<!-- TOC -->` 目录块的漂移偏差并支持无损注入与更新。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_headings` | Extract Markdown headings with levels, line numbers, and GFM slugs. | 提取 Markdown 标题层级、行号与 GFM 锚点（自动消歧）。 |
| `generate_toc` | Render a deterministic Markdown TOC block for selected heading depths. | 按指定标题层级范围生成确定性 Markdown 目录块。 |
| `check_toc_drift` | Verify whether an existing `<!-- TOC -->` block matches document headings. | 校验现有 `<!-- TOC -->` 目录块是否与正文标题保持一致。 |
| `inject_toc` | Insert or update a `<!-- TOC -->` block inside a Markdown document. | 在文档中安全插入或原地更新 `<!-- TOC -->` 目录块。 |

## CLI Usage / 命令行用法

```bash
python -m src.md_toc_injector --list-tools

python -m src.md_toc_injector --tool generate_toc --args '{"markdown":"# Title\n## Setup\n### Install\n## Usage","min_level":2,"max_level":3}'
```

## Testing / 测试

```bash
python -m pytest -q
```
