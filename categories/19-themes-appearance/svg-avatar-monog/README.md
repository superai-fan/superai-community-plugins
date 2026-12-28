# Accessible Initials & Monogram SVG Forge (`svg-avatar-monog`)

无障碍姓名首字母与双语徽标头像工坊 — Pure Python 3.12 stdlib MCP plugin generating deterministic color-hashed SVG monogram avatars for Latin and CJK names with automatic WCAG AA contrast verification.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_monogram_avatar` | Render an accessible monogram SVG avatar in circle/squircle/rounded/square shape / 生成无障碍首字母 SVG 头像 |
| `extract_initials` | Extract Latin or CJK initials cleanly from display names / 智能提取拉丁文或中文姓名缩写 |
| `pick_avatar_colors` | Hash a name to a palette color with guaranteed AA ink contrast / 确定性哈希配色并保证 AA 对比度 |
| `generate_avatar_batch` | Generate multiple avatars and a zero-CDN HTML preview strip / 批量生成头像及零 CDN HTML 预览 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_avatar_monog --list-tools
python -m src.svg_avatar_monog --tool generate_monogram_avatar --args '{"name": "Ada Lovelace", "shape": "squircle"}'
python -m src.svg_avatar_monog --tool extract_initials --args '{"name": "王小明"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
