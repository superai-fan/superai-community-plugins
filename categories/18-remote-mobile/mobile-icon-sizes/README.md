# mobile-icon-sizes

**iOS/Android/PWA App-Icon Asset Matrix** / **多端应用图标分辨率与安全区清单器**

Pure Python 3.12 stdlib plugin (`superai-mobile-icon-sizes`, category `远程与移动端`, mode `cloud_mcp`) for validating iOS AppIcon, Android adaptive/legacy icons, and PWA maskable icon inventories.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_icon_matrix` | Check icon assets for missing sizes, non-square shapes, iOS alpha issues, and safe-zone margin violations. | 审计多端图标尺寸缺漏、非正方形、iOS 透明通道与安全区边距问题。 |
| `get_required_icon_specs` | Return canonical required icon specs for iOS, Android, and PWA. | 查询 iOS、Android 与 PWA 的标准图标规格列表。 |
| `compute_safe_zone_box` | Calculate inner safe-circle dimensions for Android adaptive and PWA maskable icons. | 计算 Android 自适应与 PWA maskable 图标的内切安全区像素范围。 |
| `render_icon_checklist_md` | Export a Markdown checklist matrix of present vs missing icons. | 导出包含齐备与缺漏状态的 Markdown 图标核对表。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_icon_sizes --list-tools
python -m src.mobile_icon_sizes --tool get_required_icon_specs --args '{"platforms": ["ios", "pwa"]}'
python -m src.mobile_icon_sizes --tool compute_safe_zone_box --args '{"size_px": 512, "platform": "pwa"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
