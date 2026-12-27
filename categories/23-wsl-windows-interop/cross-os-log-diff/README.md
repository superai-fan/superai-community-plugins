# cross-os-log-diff — Cross-OS Build/Test Log Normalizer & Diff / 跨平台构建测试日志归一化与差异对比器

Clean-room, zero-dependency Python 3.12 MCP plugin that strips ANSI escapes, ISO/clock timestamps, CRLF line endings, timing durations, and OS path-separator noise to compare Windows and Linux/WSL build/test logs accurately.

无外部依赖的纯 Python 3.12 MCP 插件，通过清除 ANSI 转义、时间戳、CRLF 换行、耗时抖动与路径分隔符噪声，对 Windows 与 Linux/WSL 双端构建及测试日志进行精确差异对比。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `normalize_build_log` | Strip ANSI escapes, CRLF, timestamps, durations, and normalize Windows/WSL path prefixes into canonical lines. / 清除 ANSI 转义、CRLF、时间戳与耗时并归一化双端路径前缀。 |
| `diff_cross_os_logs` | Normalize two logs (e.g. Windows vs WSL) and return unified diff, equivalence flag, and noise stats. / 归一化两份双端日志并返回 unified diff、是否等价与噪声剔除统计。 |
| `extract_log_errors` | Extract error/failure/warning lines after normalization for quick root-cause triage. / 归一化后提取错误、失败与警告行以便快速排障。 |
| `summarize_log_noise` | Quantify ANSI codes, CRLF endings, timestamps, durations, and backslash path tokens found in a log. / 统计日志中 ANSI、CRLF、时间戳、耗时与反斜杠路径噪声数量。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_log_diff --list-tools

python -m src.cross_os_log_diff --tool normalize_build_log --args '{"log_text":"2026-12-26T10:00:01Z \u001b[32mPASS\u001b[0m /mnt/e/app/test_a.py in 0.42s\r\n"}'

python -m src.cross_os_log_diff --tool diff_cross_os_logs --args '{"log_a":"2026-12-26T10:00:00Z PASS 0.12s\r\n","log_b":"2026-12-26T11:00:00Z PASS 0.85s\n"}'

python -m src.cross_os_log_diff --tool extract_log_errors --args '{"log_text":"INFO ok\nERROR boom\nWARNING slow\n"}'

python -m src.cross_os_log_diff --tool summarize_log_noise --args '{"log_text":"\u001b[31mFAIL\u001b[0m 12:00:00 1.2s\r\n"}'
```
