# Design Token to Tailwind CSS Theme Compiler (`superai-tailwind-v4-theme`)

Pure Python 3.12 stdlib compiler for W3C DTCG JSON design tokens to Tailwind v4 `@theme` CSS blocks and utility class maps.

纯 Python 3.12 标准库实现的 DTCG 设计令牌转 Tailwind v4 `@theme` 编译器与差异分析工具。

## Features / 核心功能

- **DTCG Alias Resolution / 别名引用解析**: Resolves `{group.token}` references recursively with cycle detection.
- **CSS `@theme` Compilation / `@theme` 编译**: Emits clean Tailwind v4 namespaces (`--color-*`, `--spacing-*`, `--radius-*`, `--shadow-*`, `--text-*`, `--font-*`).
- **Utility Map / 工具类映射**: Generates concrete utility class previews (`bg-*`, `text-*`, `p-*`, `rounded-*`, `shadow-*`).
- **Token Diff / 令牌差异比对**: Reports added, removed, changed, and type-changed tokens across versions.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `compile_theme_css` | Compile DTCG JSON tokens into a Tailwind v4 `@theme` CSS block with alias resolution. |
| `build_utility_map` | Produce utility class mappings derived from compiled design tokens. |
| `diff_token_sets` | Compare two DTCG token trees for added, removed, changed, and type-mismatched tokens. |
| `validate_dtcg_tokens` | Validate DTCG token structure, `$type` values, unresolved references, and cyclic aliases. |

## CLI Usage / 命令行用法

```bash
python -m src.tailwind_v4_theme --list-tools

python -m src.tailwind_v4_theme --tool compile_theme_css --args '{"include_inline": false}'

python -m src.tailwind_v4_theme --tool validate_dtcg_tokens --args '{}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
