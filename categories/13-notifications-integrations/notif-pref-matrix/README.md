# User Notification Preference & Channel Matrix (`superai-notif-pref-matrix`)

Pure Python 3.12 standard-library engine for evaluating user notification preferences across event categories and delivery channels. Honors mandatory security overrides, quiet hours, digest fallbacks, global unsubscribes, and cohort reach reporting.

基于 Python 3.12 纯标准库的用户多渠道通知偏好与退订矩阵引擎，支持按事件×渠道解析投递策略、安全类强制透传、免打扰回退摘要、退订回执与群体触达率分析。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `resolve_delivery_channels` | Compute effective delivery channels for an event honoring overrides and quiet hours | 计算某事件的实际投递渠道（含强制透传、免打扰与摘要兜底） |
| `audit_preference_matrix` | Validate a user preference matrix for invalid channels and mandatory opt-out attempts | 审计用户偏好矩阵中的非法渠道及误退订强制通知风险 |
| `build_unsubscribe_receipt` | Process an unsubscribe/opt-out request respecting mandatory event locks | 处理退订请求并生成带撤销令牌哈希的合规回执 |
| `summarize_channel_reach` | Measure immediate, digest, and suppressed reach across a user cohort | 统计用户群体对某类事件的即时触达、摘要兜底与静默抑制率 |

## CLI Usage / 命令行用法

```bash
python -m src.notif_pref_matrix --list-tools

python -m src.notif_pref_matrix --tool resolve_delivery_channels --args '{"event_type":"security_alert","preferences":{"global_unsubscribe":true},"timestamp":"2026-06-30T02:00:00Z"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
