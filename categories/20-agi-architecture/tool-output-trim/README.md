# Large Tool-Result Truncator & Summarizer (`superai-tool-output-trim`)

**English** | Pure Python 3.12 stdlib MCP plugin that compacts oversized JSON objects, arrays, Markdown tables, and text logs into token budgets while preserving structure, keys, error lines, head/tail samples, and explicit omission counts.

**中文** | 纯 Python 3.12 标准库 MCP 插件，按目标 Token 预算对超大 JSON 对象、列表、Markdown 表格与日志文本执行保结构压缩，保留键名、错误行、首尾样本与省略数量提示。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `trim_json_payload` | Compact deep/wide JSON preserving keys, counts, and samples / 保结构压缩超大 JSON 并保留键名、计数与首尾样本 |
| `trim_log_output` | Trim long logs keeping error/warn lines plus head and tail / 压缩长日志并优先保留错误/警告行与首尾上下文 |
| `trim_markdown_table` | Compact tall Markdown tables keeping header and boundary rows / 压缩长 Markdown 表格并保留表头与首尾样本行 |
| `trim_auto` | Auto-detect payload format and fit within max_tokens budget / 自动识别返回格式并压缩到指定 Token 预算内 |

## CLI Usage / 命令行用法

```bash
python -m src.tool_output_trim --list-tools
python -m src.tool_output_trim --tool trim_log_output --args '{"text":"info 1\nERROR boom\ninfo 2\ninfo 3","max_lines":3}'
```
