# Email Quote-Stripper & Thread Normalizer (`superai-email-thread-clean`)

Pure Python 3.12 standard-library utility for preparing raw email conversations for indexing, summaries, or ticket syncing. Strips nested `>` reply quotes, mobile signatures, and confidentiality footers, normalizes `Re:`/`Fwd:` subjects, and reconstructs clean chronological threads.

基于 Python 3.12 纯标准库的邮件引用层清洗与会话整理器，支持剥离多层 `>` 引用、移动端签名与法务免责声明，规范化主题前缀并重构按时间排序的精简会话。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `strip_email_quotes` | Remove nested reply quote blocks, `On ... wrote:` headers, and mobile signatures | 剥离多层 `>` 引用块、回复引导行及移动端默认签名 |
| `strip_legal_footers` | Remove trailing confidentiality disclaimers and unsubscribe boilerplate | 检测并清除邮件末尾的法务保密声明与退订模板行 |
| `normalize_email_thread` | Clean, deduplicate, and chronologically order a multi-message email thread | 清洗、去重并按时间顺序重构多封往来邮件会话 |
| `summarize_thread_compression` | Measure character, line, and estimated token savings after thread cleaning | 统计清洗前后的字符、行数与估算 Token 压缩率 |

## CLI Usage / 命令行用法

```bash
python -m src.email_thread_clean --list-tools

python -m src.email_thread_clean --tool strip_email_quotes --args '{"body":"Looks good!\n\nOn Mon, Jun 29, 2026 Alice wrote:\n> Previous line\n\nSent from my phone"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
