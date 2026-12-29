# Branded Call-to-Action QR Frame SVG Kit (`svg-qr-frame-kit`)

品牌引导语二维码外框纯 SVG 模板套件 — Pure Python 3.12 stdlib MCP plugin wrapping binary QR matrices into crisp zero-CDN branded SVG cards with CTA scan-me badges, quiet-zone validation (`>= 4` modules), and contrast checks.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `render_qr_frame_svg` | Wrap a QR matrix inside a branded CTA SVG frame card / 生成带引导语的纯 SVG 二维码卡片 |
| `validate_qr_matrix` | Check matrix geometry, quiet-zone width, and contrast ratio / 校验矩阵结构、静区与对比度 |
| `list_frame_styles` | List available frame layouts (`card`, `badge_bottom`, `badge_top`, `minimal`) / 查看外框模板列表 |
| `make_sample_qr_matrix` | Generate a deterministic demo matrix with finder patterns / 生成用于预览的示例矩阵 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_qr_frame_kit --list-tools
python -m src.svg_qr_frame_kit --tool make_sample_qr_matrix --args '{"size": 21}'
python -m src.svg_qr_frame_kit --tool list_frame_styles --args '{}'
```

## Testing / 测试

```bash
python -m pytest -q
```
