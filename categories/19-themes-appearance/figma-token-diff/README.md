# Design Token Version Diff & Migration Mapper (`superai-figma-token-diff`)

Pure Python 3.12 stdlib diff engine for W3C DTCG design tokens with rename detection and CSS codemod generation.

纯 Python 3.12 标准库实现的设计令牌版本差异分析、重命名检测与 CSS 变量迁移映射器。

## Features / 核心功能

- **Full Change Classification / 完整变更分类**: Detects `added`, `removed`, `renamed` (1:1 matching by `$type` + `$value`), `changed`, and `type_changed` tokens.
- **SemVer Impact / 版本影响评估**: Automatically classifies the diff as `none`, `patch`, `minor`, or `major`.
- **CSS Codemod Map / CSS 替换映射**: Converts renamed tokens into `--old-var -> --new-var` maps and applies them directly to CSS text.
- **Migration Report / 迁移报告**: Emits a structured Markdown changelog table ready for PR descriptions.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `diff_tokens` | Diff v1 and v2 DTCG token trees with rename detection and SemVer impact grading. |
| `build_css_codemod` | Build a CSS custom-property rename map and optionally transform sample CSS text. |
| `render_migration_md` | Render a concise Markdown migration guide covering renames, removals, value edits, and additions. |
| `summarize_token_tree` | Summarize a single DTCG token tree by top-level group and `$type` counts. |

## CLI Usage / 命令行用法

```bash
python -m src.figma_token_diff --list-tools

python -m src.figma_token_diff --tool diff_tokens --args '{"v1": {"color": {"blue": {"$type": "color", "$value": "#2563eb"}}}, "v2": {"color": {"brand": {"$type": "color", "$value": "#2563eb"}}}}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
