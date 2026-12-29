# Prompt & Schema Minifier / 提示词与 Schema 精简器

Pure-Python 3.12 stdlib lossless and near-lossless compactor for prompts and JSON Schemas: strips redundant whitespace, HTML comments, decorative Markdown rules, and schema metadata noise while reporting exact token savings.
纯 Python 3.12 标准库提示词与 JSON Schema 精简器，移除冗余空白、HTML 注释、装饰性分隔线及无关元数据，保留核心指令并报告 Token 节省率。

- Homepage: <https://superai.fan/plugins/prompt-minify-kit>
- License: MIT

## Features / 核心功能

- **Fence-Safe Prompt Minification**: Collapses trailing spaces, multi-blank lines, HTML comments (`<!-- ... -->`), decorative dividers (`===`, `---`), and optional bold/emphasis noise while preserving fenced code blocks untouched.
  **代码围栏安全压缩**：去除多余空行、注释与装饰字符，严格保护代码块内容不被篡改。
- **JSON Schema Compaction**: Strips `$schema`, `$id`, `$comment`, `title`, `examples`, and optional verbose descriptions, then emits tight single-line JSON.
  **JSON Schema 紧凑化**：裁剪非结构元字段并输出紧凑序列化 JSON。
- **Tool Spec Batch Minifier**: Compacts an entire MCP `TOOL_SPEC` list and computes aggregate byte/token savings.
  **工具规范批量精简**：一键精简整组 `TOOL_SPEC` 并统计总体节省率。
- **Placeholder Preservation Check**: Verifies all `{var}`, `{{var}}`, and `$var` placeholders survive minification intact.
  **占位符无损校验**：确保压缩前后所有变量占位符完全一致。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `minify_prompt` | Compact a prompt string safely preserving code fences and placeholders. |
| `minify_schema` | Strip non-essential JSON Schema metadata and emit compact serialized JSON. |
| `minify_tool_specs` | Compact an entire MCP `TOOL_SPEC` catalog with per-tool and total savings. |
| `verify_lossless_vars` | Verify placeholder parity between original and minified prompt text. |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_minify_kit --list-tools
python -m src.prompt_minify_kit --tool minify_prompt --args '{"text": "<!-- comment -->\n# Title\n\n\nAlways   answer   concisely.\n\n==========\n"}'
```

## Python API Example / Python 调用示例

```python
from src.prompt_minify_kit import handle_tool

out = handle_tool("minify_schema", {"schema": {"$schema": "https://example.com/s", "type": "object", "title": "Root", "properties": {"id": {"type": "string", "title": "ID"}}}})
print(out["ok"], out["result"]["token_savings_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
