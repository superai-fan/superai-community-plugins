# Structured Log Normalizer / 多格式日志归一化与脱敏分析器

Pure-Python 3.12 stdlib offline log parser normalizing JSON lines, logfmt, syslog, and CLF into a unified schema with automatic redaction and summary stats.
纯 Python 3.12 标准库离线多格式日志归一化插件，支持 JSON/logfmt/syslog/CLF 统一解析、隐私脱敏与统计分析。

- Homepage: <https://superai.fan/plugins/log-format-normal>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Format Parsing**: Auto-detects and parses JSON lines, `logfmt` key=value pairs, RFC-3164/5424 syslog lines, and HTTP Common/Combined Log Format entries.
  **多格式自动解析**：自动识别 JSON 行、logfmt、syslog 与 HTTP CLF 日志。
- **Unified Schema Normalization**: Emits consistent `{timestamp, level, service, message, fields, format}` objects across heterogeneous log streams.
  **统一记录模型**：将异构日志统一转换为标准字段结构。
- **Privacy Redaction**: Redacts credential-like key values, bearer authorization strings, and email addresses while tracking redaction counts.
  **敏感信息脱敏**：自动掩码凭据键值、Bearer 认证串与邮箱地址。
- **Level & Latency Summaries**: Aggregates severity counts, top services, error rates, and latency percentiles (p50/p95/max).
  **级别与延迟统计**：统计日志级别分布、错误率与耗时分位数。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `normalize_logs` | Parse mixed or single-format log text into normalized records with optional redaction. |
| `redact_logs` | Redact sensitive key-value pairs, bearer strings, and emails from raw log text. |
| `summarize_logs` | Compute level distribution, error rate, top services, and latency percentiles. |
| `filter_logs` | Filter normalized log entries by minimum level, service name, or substring query. |
| `detect_format` | Classify the dominant format (`json`, `logfmt`, `syslog`, `clf`, `plain`) of a log sample. |

## CLI Usage / 命令行用法

```bash
python -m src.log_format_normal --list-tools
python -m src.log_format_normal --tool normalize_logs --args '{"log_text": "level=info service=api msg=started latency_ms=12\n"}'
```

## Python API Example / Python 调用示例

```python
from src.log_format_normal import handle_tool

out = handle_tool("summarize_logs", {"log_text": "{\"level\": \"error\", \"service\": \"auth\", \"latency_ms\": 45}\n"})
print(out["ok"], out["result"]["level_counts"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
