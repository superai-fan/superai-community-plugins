# Border-Radius & Optical Corner Auditor (`theme-radius-qa`)

CSS 圆角层级与嵌套曲率一致性审计器 — Pure Python 3.12 stdlib MCP plugin auditing CSS `border-radius` declarations against token scales, checking concentric nesting math (`outer = inner + padding`), and snapping off-scale radii automatically.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_css_radii` | Audit CSS `border-radius` declarations against an allowed scale / 对照阶梯审计圆角声明 |
| `check_concentric_nesting` | Verify `outer_radius == inner_radius + padding` formula / 校验同心嵌套圆角曲率公式 |
| `snap_radii_to_scale` | Rewrite off-scale CSS radii to the nearest canonical step / 将偏离圆角自动吸附到标准阶梯 |
| `generate_radius_tokens` | Emit CSS variables and JSON tokens for radius scales / 生成标准圆角令牌与语义预设 |

## CLI Usage / 命令行用法

```bash
python -m src.theme_radius_qa --list-tools
python -m src.theme_radius_qa --tool check_concentric_nesting --args '{"outer_px": 16, "inner_px": 8, "padding_px": 8}'
python -m src.theme_radius_qa --tool audit_css_radii --args '{"css": ".card { border-radius: 13px; }"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
