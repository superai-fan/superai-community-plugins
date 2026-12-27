# mobile-a11y-tap

**Touch-Target Spacing & Thumb-Zone Auditor / 移动端触控热区间距与拇指区审计器**

Pure Python 3.12 stdlib plugin that audits mobile UI control rectangles against iOS (44pt) and Material/Android (48dp) minimum tap-target sizes, detects overlapping or overly crowded buttons, classifies one-handed thumb-zone reachability (`natural`, `stretch`, `hard`) for right- or left-handed grips, and renders standalone SVG overlay previews.

纯 Python 3.12 标准库插件：审计移动端控件矩形是否满足 iOS 44pt / Material 48dp 最小触控尺寸，检测重叠与过密间距，评估单手左右握持拇指可达性（`natural` / `stretch` / `hard`），并导出独立 SVG 热力图预览。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_touch_targets` | Validate element dimensions against 44/48pt standards and detect overlaps or crowded gaps. / 校验控件尺寸是否达标，检测热区重叠与过近间距。 |
| `score_thumb_zones` | Classify controls into `natural`, `stretch`, or `hard` thumb reachability zones for right/left grip. / 按左右手握持模式将控件归类到舒适、伸展与难达区域并评分。 |
| `check_target_spacing` | Measure exact edge-to-edge Euclidean distance between all control pairs and flag close pairs. / 精确计算控件两两间边缘距离并标记误触高风险控件对。 |
| `render_touch_heatmap_svg` | Render a standalone zero-CDN SVG viewport overlay color-coded by reachability and size violations. / 输出按可达性与尺寸问题着色的零 CDN 独立 SVG 视口热力预览。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_a11y_tap --list-tools

python -m src.mobile_a11y_tap --tool audit_touch_targets --args '{"standard":"ios","elements":[{"id":"submit","x":24,"y":720,"w":342,"h":48},{"id":"tiny","x":12,"y":60,"w":24,"h":24}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
