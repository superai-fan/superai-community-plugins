# Email Header & Thread Tree / 邮件头与会话树重建器

Pure-Python 3.12 stdlib RFC 5322 email header parser, reply-tree reconstructor, spoofing-cue detector, and thread timeline summarizer.
纯 Python 3.12 标准库 RFC 5322 邮件头解析、回复树重建、伪造线索检测与会话时间线摘要工具。

- Homepage: <https://superai.fan/plugins/email-thread-tree>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 5322 Header Parsing**: Extracts `Message-ID`, `In-Reply-To`, `References`, `From`, `To`, `Cc`, `Reply-To`, `Return-Path`, `Date`, `Subject`, and `Authentication-Results` via stdlib `email`.
  **标准邮件头解析**：提取线程 ID、发收件人、日期、主题及认证结果字段。
- **Conversation Thread Reconstruction**: Builds nested reply trees from `In-Reply-To` and `References` with graceful orphan handling and normalized subject grouping.
  **会话回复树重建**：还原多级回复树结构并统计根线程数与最大深度。
- **Spoofing-Cue Inspection**: Flags `From` vs `Reply-To` domain mismatches, `Return-Path` mismatches, display-name address spoofing, and failed `Authentication-Results` verdicts.
  **伪造线索识别**：检测回复地址不一致、退信域偏移、展示名冒充与认证失败标记。
- **Timeline & Markdown Rendering**: Summarizes participant counts, elapsed duration, response gaps, and emits clean indented Markdown thread trees.
  **时间线与 Markdown 导出**：汇总参与者与响应时长并渲染缩进式会话树。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_email_headers` | Parse raw RFC 5322 headers into structured JSON fields. |
| `build_thread_tree` | Rebuild nested conversation reply trees across multiple messages. |
| `detect_spoofing_cues` | Flag Reply-To, Return-Path, display-name, and auth-result spoofing cues. |
| `summarize_thread_timeline` | Summarize participants, elapsed duration, and reply gaps. |
| `render_thread_markdown` | Render an indented Markdown conversation tree and timeline summary. |

## CLI Usage / 命令行用法

```bash
python -m src.email_thread_tree --list-tools
python -m src.email_thread_tree --tool parse_email_headers --args '{"raw_headers": "Message-ID: <m1@example.com>\nFrom: Alice <alice@example.com>\nSubject: Hello\n"}'
```

## Python API Example / Python 调用示例

```python
from src.email_thread_tree import handle_tool

hdr = "Message-ID: <m1@example.com>\nFrom: Alice <alice@example.com>\nReply-To: bob@other.test\nSubject: Hi\n"
out = handle_tool("detect_spoofing_cues", {"raw_headers": hdr})
print(out["ok"], out["result"]["risk_level"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
