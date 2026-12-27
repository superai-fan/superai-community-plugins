# mobile-deep-qr

**App-Link Universal QR & Fallback Sheet** / **多端下载与深链二维码落地卡片生成器**

Pure Python 3.12 stdlib plugin (`superai-mobile-deep-qr`, category `远程与移动端`, mode `cloud_mcp`) for building zero-CDN HTML smart app-link landing cards, inline SVG matrix previews, fallback hygiene checks, and iOS/Android domain association manifests.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_landing_card_html` | Build a zero-CDN, zero-JS HTML landing card with inline SVG matrix and OS fallback links. | 构建零 CDN 零脚本的多端深链落地卡片 HTML 与回退下载按钮。 |
| `generate_deeplink_matrix_svg` | Render a deterministic inline SVG matrix preview for a deep-link URL. | 为深链 URL 渲染确定性内联 SVG 矩阵预览图。 |
| `audit_app_link_spec` | Audit HTTPS enforcement, platform fallbacks, and custom scheme hygiene. | 审计 HTTPS 强制、三端回退完整性与自定义协议规范。 |
| `build_association_manifests` | Generate iOS AASA and Android assetlinks JSON skeleton documents. | 生成 iOS AASA 与 Android assetlinks 关联配置骨架。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_deep_qr --list-tools
python -m src.mobile_deep_qr --tool audit_app_link_spec --args '{"universal_url": "https://app.example.test/open", "ios_store_url": "https://ios.example.test/app", "android_store_url": "https://android.example.test/app", "web_fallback_url": "https://web.example.test/app"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
