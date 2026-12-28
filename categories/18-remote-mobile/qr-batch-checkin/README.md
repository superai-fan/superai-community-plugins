# qr-batch-checkin

**Offline Event-Ticket & Check-In Code Kit** / **离线活动签到码与防伪核销套件**

Pure Python 3.12 stdlib plugin (`superai-qr-batch-checkin`, category `远程与移动端`, mode `hybrid`) for issuing HMAC-SHA256-signed offline event check-in codes with deterministic inline SVG ticket matrices, constant-time verification, duplicate-redemption detection, and zero-CDN printable HTML ticket sheets.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `issue_ticket_batch` | Sign attendee check-in codes with a caller-provided ephemeral key and generate SVG matrices. | 使用调用方临时密钥批量签发签到码与纯 SVG 校验矩阵。 |
| `verify_checkin_code` | Verify signature, event ID, and expiry using constant-time `hmac.compare_digest`. | 恒定时间验证签到码签名、场次 ID 与有效期。 |
| `redeem_ticket_offline` | Process scan events offline and detect invalid, wrong-event, expired, or duplicate scans. | 离线批量核销扫码记录并拦截伪造、错场、过期与重复核销。 |
| `render_ticket_sheet_html` | Render a zero-CDN, zero-JS printable HTML ticket contact sheet. | 渲染零 CDN 零脚本的可打印活动票卡汇总页。 |

## CLI Usage / 命令行用法

```bash
python -m src.qr_batch_checkin --list-tools
python -m src.qr_batch_checkin --tool issue_ticket_batch --args '{"event_id": "conf2026", "signing_key": "demo-ephemeral-key", "attendees": [{"id": "u01", "name": "Alice", "tier": "VIP"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
