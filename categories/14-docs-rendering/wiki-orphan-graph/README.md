# Docs Knowledge Graph & Orphan Page Finder / 文档知识图谱与孤岛页面排查器

**Plugin ID:** `superai-wiki-orphan-graph`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library link-graph analyzer for documentation wikis: extracts both standard Markdown relative links and `[[WikiLink]]` references, computes pure-Python PageRank hub scores, identifies unreachable orphan pages, isolated nodes, and dead-end stubs, and renders color-coded Mermaid sitemap flowcharts.

纯 Python 3.12 标准库实现的文档知识图谱与孤岛页分析工具，同时解析 Markdown 相对链接与 `[[WikiLink]]` 双链引用，计算 PageRank 枢纽页得分，排查不可达孤岛页、完全孤立节点与死胡同短页，并渲染着色 Mermaid 站点地图。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_wiki_graph` | Parse Markdown and `[[WikiLink]]` edges into a directed doc graph. | 解析 Markdown 链接与双链并构建有向文档知识图谱。 |
| `rank_pages_pagerank` | Rank wiki pages using pure-Python power-iteration PageRank. | 使用纯 Python 幂迭代 PageRank 算法计算枢纽页权重。 |
| `find_orphan_and_dead_ends` | Detect unreachable orphans, isolated pages, and dead-end stubs. | 排查不可达孤岛页、完全孤立节点与死胡同短页。 |
| `render_sitemap_mermaid` | Render a color-coded Mermaid `flowchart` knowledge-graph sitemap. | 渲染区分枢纽页、孤岛页与死胡同页的 Mermaid 站点地图。 |

## CLI Usage / 命令行用法

```bash
python -m src.wiki_orphan_graph --list-tools

python -m src.wiki_orphan_graph --tool find_orphan_and_dead_ends --args '{"pages":[{"path":"index.md","title":"Home","markdown":"See [[Guide]]"},{"path":"guide.md","title":"Guide","markdown":"Hello"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
