# Email HTML, SPF/DKIM & Deliverability Linter (`superai-email-deliver-lint`)

Pure Python 3.12 standard-library deliverability auditor for transactional and digest emails. Performs static `html.parser` checks, validates SPF and DMARC DNS record strings offline (zero DNS/network calls), and scores spam-trigger phrasing risk.

基于 Python 3.12 纯标准库的邮件模板与送达率合规体检器，离线静态检查 HTML 邮件模板、SPF/DMARC 记录语法及反垃圾风控指标（零网络调用）。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_email_html` | Audit email HTML for inline CSS, dark mode, alt text, clipping size, and unsubscribe link | 审计邮件 HTML 的内联样式、深色模式、图片 alt、体积裁剪及退订链接 |
| `audit_spf_record` | Validate `v=spf1` DNS TXT record syntax, lookup budget (<=10), and `all` policy | 校验 `v=spf1` 记录语法、10 次 DNS 查询预算与 `all` 策略 |
| `audit_dmarc_record` | Validate `v=DMARC1` DNS TXT record tags, enforcement level, and reporting URIs | 校验 `v=DMARC1` 记录标签、强制策略等级与报告地址 |
| `score_spam_risk` | Score subject/body deliverability risk from caps, punctuation, triggers, and links | 评估主题与正文的大写占比、感叹号密度、敏感词与链接比例风险 |

## CLI Usage / 命令行用法

```bash
python -m src.email_deliver_lint --list-tools

python -m src.email_deliver_lint --tool audit_spf_record --args '{"record":"v=spf1 include:mail.example.com -all"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
