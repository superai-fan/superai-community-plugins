# CSS Design Token & Variable Refactorer (`superai-css-var-migrator`)

Pure Python 3.12 stdlib CSS custom-property extractor, migrator, and dead-token auditor.

纯 Python 3.12 标准库实现的 CSS 设计变量迁移、未使用令牌清理与覆盖率评分工具。

## Features / 核心功能

- **Literal Extraction / 硬编码字面量提取**: Finds `#RGB`/`#RRGGBB`, `rgb(...)`/`rgba(...)`, and `px` spacing/font/radius literals outside custom-property definitions.
- **Semantic Migration / 语义令牌替换**: Maps exact or nearest-color hex literals to existing `var(--token)` entries and rewrites stylesheets cleanly.
- **Hygiene Audit / 冗余与阴影审计**: Detects unused `--*` declarations, undefined `var(--*)` references, and duplicate/shadowed definitions within the same selector scope.
- **Adoption Scoring / 令牌覆盖率评分**: Measures the ratio of tokenized values vs hardcoded literals.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `extract_literals` | Extract hardcoded hex, rgb/rgba, and px values with frequency counts and proposed semantic token names. |
| `migrate_css_tokens` | Rewrite CSS replacing hardcoded color/px values with `var(--...)` using an explicit or auto-generated token map. |
| `audit_custom_props` | Find unused, undefined, and shadowed CSS custom properties plus token adoption score. |
| `prune_unused_vars` | Emit a cleaned stylesheet removing unused custom property declarations. |

## CLI Usage / 命令行用法

```bash
python -m src.css_var_migrator --list-tools

python -m src.css_var_migrator --tool extract_literals --args '{"css": ".btn { color: #ffffff; background: #2563eb; padding: 12px; }"}'

python -m src.css_var_migrator --tool audit_custom_props --args '{"css": ":root { --a: #fff; --unused: #000; } .card { color: var(--a); }"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
