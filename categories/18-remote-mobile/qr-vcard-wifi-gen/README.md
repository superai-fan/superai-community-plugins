# qr-vcard-wifi-gen

**Offline SVG QR Payload & vCard Builder / 离线 SVG 二维码与名片封包器**

Pure Python 3.12 stdlib plugin that generates RFC 6350 vCard 4.0 contact cards, Wi-Fi provisioning strings (`WIFI:T:...`), and compact `VEVENT` calendar payloads with strict delimiter escaping, security checks (e.g., WEP/open warnings), and deterministic standalone offline SVG matrix previews.

纯 Python 3.12 标准库插件：生成严格转义的 RFC 6350 vCard 4.0 电子名片、Wi-Fi 配网载荷与 `VEVENT` 日程载荷，附带安全检查与零外部依赖的确定性离线 SVG 矩阵预览图。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `build_vcard_payload` | Generate an RFC 6350 vCard 4.0 payload with proper escaping and optional SVG matrix preview. / 生成 RFC 6350 vCard 4.0 载荷与可选 SVG 矩阵预览。 |
| `build_wifi_qr_payload` | Generate a `WIFI:` provisioning payload with escaping and auth-security warnings (WEP/nopass). / 生成严格转义的 `WIFI:` 配网载荷及加密安全提示。 |
| `build_calendar_qr_payload` | Build a compact `BEGIN:VCALENDAR` / `VEVENT` QR payload from start/end ISO timestamps. / 根据起止 ISO 时间生成精简 `VEVENT` 日程二维码载荷。 |
| `render_svg_matrix_preview` | Render a standalone zero-CDN SVG matrix preview with finder patterns and payload digest metadata. / 输出含定位框与摘要元信息的零 CDN 独立 SVG 矩阵预览图。 |

## CLI Usage / 命令行用法

```bash
python -m src.qr_vcard_wifi_gen --list-tools

python -m src.qr_vcard_wifi_gen --tool build_vcard_payload --args '{"full_name":"Ada Lovelace","org":"Example Labs","phone":"+1-555-0100","email":"ada@example.test","url":"https://app.example.com"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
