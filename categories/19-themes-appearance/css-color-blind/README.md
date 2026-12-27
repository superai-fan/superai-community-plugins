# Stylesheet CVD-Safe Color Pair Auditor (`css-color-blind`)

样式表色觉友好配色组合静态审计器 — Pure Python 3.12 stdlib MCP plugin extracting semantic CSS colors and verifying Protanopia, Deuteranopia, and Tritanopia perceptual separation with icon-fallback hints and CVD-safe palette presets.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_css_cvd_safety` | Extract semantic colors from CSS and check pairwise CVD separation / 提取 CSS 语义色并校验色觉区分度 |
| `simulate_cvd_color` | Simulate any hex color under protanopia, deuteranopia, tritanopia, and achromatopsia / 模拟色盲视角色值 |
| `check_cvd_pair` | Measure perceptual distance and WCAG contrast between two colors across CVD types / 校验双色色觉差异 |
| `suggest_cvd_semantic_palette` | Emit a verified CVD-safe semantic palette with icon cues / 生成色盲友好语义状态配色 |

## CLI Usage / 命令行用法

```bash
python -m src.css_color_blind --list-tools
python -m src.css_color_blind --tool check_cvd_pair --args '{"color_a": "#dc2626", "color_b": "#16a34a"}'
python -m src.css_color_blind --tool suggest_cvd_semantic_palette --args '{}'
```

## Testing / 测试

```bash
python -m pytest -q
```
