# mobile-card-bridge

**Mobile-First Command & Approval Bridge / 移动端轻指令与审批卡片桥**

Pure Python 3.12 stdlib plugin that generates zero-CDN mobile-viewport approval cards (JSON + escaped self-contained HTML), signs and verifies ephemeral caller-keyed HMAC-SHA256 TTL approval tokens using constant-time `hmac.compare_digest`, and compresses verbose logs into collapsible mobile-friendly sections.

纯 Python 3.12 标准库插件：生成零 CDN 移动端视口审批卡片（JSON + 严格转义的自包含 HTML），基于调用方传入的临时密钥进行 HMAC-SHA256 TTL 审批令牌签名与常量时间验签，并将冗长日志折叠压缩为适合小屏浏览的分段摘要。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `build_approval_card` | Build a zero-CDN mobile-viewport HTML/JSON approval card with escaped fields and large touch targets. / 生成零 CDN 移动端审批卡片（JSON 与转义 HTML），具备大触控按钮与风险分级样式。 |
| `sign_approval_token` | Sign a TTL-bounded HMAC-SHA256 approval token using a caller-provided ephemeral key (min 16 bytes). / 使用调用方提供的临时密钥（至少 16 字节）签发带过期时间的 HMAC-SHA256 审批令牌。 |
| `verify_approval_token` | Verify token signature (constant-time), expiry, card/action binding, and optional nonce replay set. / 常量时间校验令牌签名、有效期、卡片/动作绑定关系及可选 nonce 防重放集合。 |
| `compress_mobile_log` | Deduplicate and group verbose terminal logs into collapsible mobile sections prioritizing errors. / 将冗长日志按模板去重并分组为折叠式移动端视图，优先高亮错误上下文。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_card_bridge --list-tools

python -m src.mobile_card_bridge --tool build_approval_card --args '{"card_id":"apr-101","title":"Restart edge worker","requester":"ops-bot","action_summary":"Drain and restart node-a.example.test","risk_level":"medium","metadata":{"target":"node-a.example.test","window":"5m"}}'

python -m src.mobile_card_bridge --tool compress_mobile_log --args '{"log_text":"INFO ok 1\nINFO ok 2\nERROR timeout on node-a.example.test\nINFO done","include_html":true}'
```

## Security Notes / 安全说明

- No hardcoded keys: signing and verification require an explicit caller-provided ephemeral key.
- Zero CDN / zero external scripts: generated HTML uses inline CSS and native `<details>` elements only.
- Constant-time signature verification via `hmac.compare_digest`.

## Testing / 测试

```bash
python -m pytest -q
```
