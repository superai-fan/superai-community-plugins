# Command Palette Engine / 命令面板与快捷键引擎

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

Pure-Python 3.12 stdlib MCP plugin for building keyboard shortcut registries and command palettes:

- **`rank_commands`**: Fuzzy subsequence scoring with prefix, word-boundary, camelCase, and consecutive-match bonuses, optional category filter, and MRU recency boost.
- **`detect_conflicts`**: Normalizes keybinding strings (modifier ordering and aliases such as `Control`/`Ctrl`, `Meta`/`Cmd`, `Option`/`Alt`) and reports `hard` (same scope) and `contextual` (different scope) conflicts.
- **`export_palette`**: Groups commands by category and exports a structured JSON spec and/or a 100% self-contained HTML command-palette preview (inline CSS, escaped markup, zero external assets).

### CLI Usage

```bash
python -m src.cmd_palette_engine --list-tools
python -m src.cmd_palette_engine --tool detect_conflicts --args '{"commands":[{"id":"a","label":"Open","keybinding":"Ctrl+P"},{"id":"b","label":"Print","keybinding":"control+p"}]}'
```

## 中文

纯 Python 3.12 标准库实现的命令面板与快捷键 MCP 插件：

- **`rank_commands`**：支持前缀、词边界、驼峰命名、连续命中加分的模糊子序列评分，支持分类筛选与 MRU（最近使用）权重提升。
- **`detect_conflicts`**：标准化快捷键写法（修饰键排序及 `Control`/`Ctrl`、`Meta`/`Cmd`、`Option`/`Alt` 别名归并），区分同作用域硬冲突（`hard`）与跨作用域上下文冲突（`contextual`）。
- **`export_palette`**：按分类分组并导出 JSON 规范及/或完全自包含的 HTML 命令面板预览（内联 CSS，严格转义，无任何外部依赖）。

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
