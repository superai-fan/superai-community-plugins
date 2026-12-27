# px vs rem/em/dvh CSS Unit Consistency QA (`css-unit-auditor`)

CSS 像素与相对单位一致性静态审计器 — Pure Python 3.12 stdlib MCP plugin auditing stylesheets for raw `px` fonts, `100vh` mobile traps vs `100dvh`, fixed `line-height` units, and mixed spacing units, with deterministic `px`-to-`rem` and `100dvh` patching.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_css_units` | Detect px fonts, 100vh traps, fixed line-heights, and unit mixing / 全面审计 CSS 单位一致性 |
| `summarize_unit_usage` | Count occurrences of every CSS unit across properties / 统计各属性单位分布频次 |
| `convert_px_to_rem` | Convert `px` lengths on selected properties to `rem` / 将指定属性的 `px` 转换为 `rem` |
| `patch_vh_to_dvh` | Add progressive `100dvh` declarations after `100vh` rules / 为 `100vh` 补齐 `100dvh` 渐进增强 |

## CLI Usage / 命令行用法

```bash
python -m src.css_unit_auditor --list-tools
python -m src.css_unit_auditor --tool audit_css_units --args '{"css": "body { font-size: 16px; min-height: 100vh; }"}'
python -m src.css_unit_auditor --tool convert_px_to_rem --args '{"css": "p { font-size: 16px; padding: 24px; }"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
