# Long Markdown Splitter & Frontmatter Kit (`md-section-split`)

**长篇 Markdown 按章节拆分与索引构建器** — Pure Python 3.12 stdlib splitter turning monolithic Markdown guides into ordered chapter files (returned purely in memory as structured JSON) with clean unique slugs, YAML frontmatter, prev/next navigation bars, and sidebar TOC manifests.

## MCP Tools

- `split_markdown_sections`: splits Markdown by `split_level` (default H2) skipping fenced code blocks, returning filenames, slugs, frontmatter, and nav-linked contents.
- `build_sidebar_index`: returns a structured sidebar navigation manifest and Markdown TOC index pointing to generated chapter files.
- `estimate_split_plan`: previews chapter sizes, reading minutes, and warns about tiny or oversized split chunks before writing anything.
- `merge_chapter_bundle`: reassembles split chapters cleanly back into a single monolithic Markdown document.

## CLI Usage

```bash
python -m src.md_section_split --list-tools
python -m src.md_section_split --tool estimate_split_plan --args '{"markdown": "# Book\n\n## Ch 1\nHello\n\n## Ch 2\nWorld"}'
```

## 中文说明

纯 Python 标准库长篇 Markdown 拆分器，跳过代码块按指定标题层级生成章节对象、唯一文件名、前置元数据、上下章导航链接与侧边栏索引。
