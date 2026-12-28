# Bilingual Notification Template & Slot QA (`superai-notif-template-qa`)

Pure Python 3.12 standard-library validator for bilingual EN/ZH notification templates. Verifies `{slot}` / `{{slot}}` parity, checks fallback defaults, flags unsafe HTML tags and tone issues, simulates worst-case channel lengths, and renders safely with HTML escaping.

基于 Python 3.12 纯标准库的双语通知模板槽位完整性与防截断校验器，支持中英文占位符对齐、兜底默认值审计、危险 HTML 检测、最坏长度仿真与安全转义渲染。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_bilingual_template` | Check EN/ZH template pair for slot parity, fallbacks, unsafe HTML, and tone | 检查中英文模板对的槽位一致、默认值、危险标签与语气问题 |
| `render_safe_template` | Substitute template slots safely with fallback defaults and optional HTML escaping | 使用兜底值与 HTML 转义安全渲染模板并报告未解析槽位 |
| `check_channel_length_budget` | Simulate worst-case rendered lengths against push/sms/subject/card caps | 结合最大样例变量值校验推送/短信/邮件标题/卡片字数上限 |
| `audit_template_catalog` | Batch-audit a catalog of bilingual templates and summarize pass/fail counts | 批量审计多条双语模板并汇总通过率与高频问题 |

## CLI Usage / 命令行用法

```bash
python -m src.notif_template_qa --list-tools

python -m src.notif_template_qa --tool audit_bilingual_template --args '{"template_id":"deploy_done","en":"Deployed {service} v{version}","zh":"已发布 {service} v{version}","channel":"push"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
