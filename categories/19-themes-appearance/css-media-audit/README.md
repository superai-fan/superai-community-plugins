# Reduced-Motion, Contrast & Dark Media QA (`css-media-audit`)

CSS 偏好媒体查询完整性静态审计器 — Pure Python 3.12 stdlib MCP plugin auditing stylesheets for `prefers-color-scheme`, `prefers-reduced-motion`, `prefers-contrast`, and `forced-colors` coverage with ready-to-use remediation snippets.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_preference_media` | Score CSS coverage across user-preference media queries / 评估用户偏好媒体查询覆盖率与问题清单 |
| `extract_media_queries` | Parse and classify all `@media` blocks in a stylesheet / 提取并分类样式表中的 `@media` 块 |
| `check_motion_guards` | Detect `animation`/`transition` rules lacking reduced-motion guards / 检查动效声明的减动效保护 |
| `generate_media_snippets` | Emit drop-in boilerplate CSS for missing preference queries / 生成缺失偏好查询的补全 CSS 片段 |

## CLI Usage / 命令行用法

```bash
python -m src.css_media_audit --list-tools
python -m src.css_media_audit --tool audit_preference_media --args '{"css": ".btn { transition: all 0.2s; }"}'
python -m src.css_media_audit --tool generate_media_snippets --args '{"include": ["reduced_motion", "forced_colors"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
