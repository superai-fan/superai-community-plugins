# Source Snippet Sync & Line-Anchor Sync (`md-code-excerpt`)

**文档代码摘录与源码行号同步校验器** — Pure Python 3.12 stdlib engine validating anchored fenced code blocks (`<!-- excerpt: path#L1-L10 -->`) inside Markdown docs against canonical source text maps, emitting unified diffs and synced Markdown outputs.

## MCP Tools

- `extract_code_excerpts`: parses anchored fenced code blocks (`<!-- excerpt: file#Lstart-Lend -->` or `<!-- excerpt: file#anchor -->`).
- `verify_code_excerpts`: compares each doc excerpt against an in-memory `sources` dict, reporting exact matches, line-anchor bounds errors, missing sources, and unified diffs.
- `sync_code_excerpts`: rewrites drifted fenced code blocks in Markdown to match canonical source slices cleanly.
- `render_excerpt_report`: outputs a Markdown drift summary with unified diff blocks.

## CLI Usage

```bash
python -m src.md_code_excerpt --list-tools
python -m src.md_code_excerpt --tool extract_code_excerpts --args '{"markdown": "<!-- excerpt: app.py#L1-L2 -->\n```py\nx = 1\n```"}'
```

## 中文说明

纯 Python 标准库文档代码摘录同步器，识别 `<!-- excerpt: path#L1-L5 -->` 锚点并对比内存源码字典，输出过期漂移差异及自动刷新后的 Markdown。
