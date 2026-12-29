# Dark/Light Elevation Contrast & Shadow QA (`theme-shadow-qa`)

明暗主题投影可见度与边界对比审计器 — Pure Python 3.12 stdlib MCP plugin auditing UI elevation specs across light and dark modes for invisible dark-on-dark shadows, weak surface separation, and overly harsh shadow opacity.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_elevation_theme` | Audit light/dark card elevation specs for shadow & border clarity / 审计明暗海拔层级投影与描边可见度 |
| `check_surface_separation` | Compute luminance delta and contrast ratio between surface and backdrop / 计算卡片底色与背景分离度 |
| `parse_shadow_layers` | Parse multi-layer CSS `box-shadow` declarations into structured metrics / 解析多层 `box-shadow` 参数 |
| `recommend_dark_elevation` | Generate dark-mode elevation tint + crisp hairline border tokens / 生成深色分层底色与描边令牌 |

## CLI Usage / 命令行用法

```bash
python -m src.theme_shadow_qa --list-tools
python -m src.theme_shadow_qa --tool recommend_dark_elevation --args '{"base_hex": "#0f172a", "levels": 4}'
python -m src.theme_shadow_qa --tool parse_shadow_layers --args '{"shadow": "0 4px 12px rgba(0, 0, 0, 0.2)"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
