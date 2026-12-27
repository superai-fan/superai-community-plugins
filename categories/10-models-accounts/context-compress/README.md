# Extractive Context Compressor / 结构化上下文压缩器

Pure-Python 3.12 stdlib extractive compressor for logs, Markdown, and technical docs: collapses repeated lines and stack-trace boilerplate while keeping headers, errors, warnings, and quantitative metrics inside a target token budget.
纯 Python 3.12 标准库抽取式上下文压缩器，折叠重复日志与冗长堆栈样板，并在 Token 预算内优先保留标题、错误、告警与量化指标。

- Homepage: <https://superai.fan/plugins/context-compress>
- License: MIT

## Features / 核心功能

- **Log Deduplication & Folding**: Normalizes timestamps/hex IDs to collapse consecutive and global repeated log lines into `[... repeated Nx]` summaries.
  **日志去重与折叠**：归一化时间戳与十六进制 ID，将重复日志折叠为计数摘要。
- **Stack-Trace Boilerplate Collapse**: Keeps root error header, exception line, and top/bottom frames while folding verbose intermediate stack lines.
  **堆栈样板折叠**：保留异常头部、末行与首尾关键帧，折叠冗长中间调用帧。
- **Salience-Ranked Markdown Compression**: Scores Markdown/document lines for headings, error/warning markers, numeric metrics, definitions, and code summaries, then packs top lines in original order up to `target_tokens`.
  **显著度排序压缩**：优先保留标题、错误/告警、数值指标与定义行，在预算内按原文顺序输出。
- **Signal Extraction**: Extracts high-signal error lines, metric snippets, and document outline independently.
  **关键信号提取**：独立提取错误行、指标与章节大纲。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compress_context` | Compress logs, Markdown, or docs to fit `target_tokens` while preserving high-salience lines. |
| `fold_logs` | Collapse repeated log lines and verbose intermediate stack-trace frames. |
| `extract_signals` | Extract headings, error/warning lines, and numeric metric lines from text. |
| `measure_compression` | Compute byte, line, and token compression telemetry between raw and compressed text. |

## CLI Usage / 命令行用法

```bash
python -m src.context_compress --list-tools
python -m src.context_compress --tool fold_logs --args '{"text": "2026-12-26 INFO ok\n2026-12-26 INFO ok\n2026-12-26 ERROR boom"}'
```

## Python API Example / Python 调用示例

```python
from src.context_compress import handle_tool

doc = "# Report\nINFO tick\nINFO tick\nERROR latency=920ms\n"
out = handle_tool("compress_context", {"text": doc, "target_tokens": 40})
print(out["ok"], out["result"]["compressed_text"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
