# MCP Config Doctor / MCP 配置诊断器

Pure-Python 3.12 stdlib offline validator, normalizer, redactor, and troubleshooter for MCP server configuration files.
纯 Python 3.12 标准库离线 MCP 服务器配置校验、标准化、脱敏与故障排查工具。

- Homepage: <https://superai.fan/plugins/mcp-config-doctor>
- License: MIT

## Features / 核心功能

- **Transport-Aware Validation**: Validates `stdio`, `sse`, and `streamable_http` entries, checks duplicate server/tool names, unresolved environment placeholders, risky interpreter flags, non-TLS remote URLs, and hardcoded credential patterns.
  **传输协议校验**：支持 `stdio`、`sse` 与 `streamable_http` 字段检查，识别重复服务名/工具名、未解析占位符、高危命令参数、非 TLS 远程地址及硬编码凭证。
- **Cross-Client Normalization**: Converts MCP server definitions between canonical, Claude Desktop (`mcpServers`), VS Code (`servers`), and Cursor layouts.
  **跨客户端格式转换**：在标准格式、Claude Desktop、VS Code 与 Cursor 配置结构间无损规范化转换。
- **Shareable Redaction**: Masks sensitive environment variables, headers, and URL credentials while preserving `${VAR}` placeholder names for safe sharing.
  **安全脱敏导出**：自动遮蔽敏感变量、请求头及 URL 内嵌凭证，同时保留占位符便于团队排查。
- **Diagnostic Checklist & Diff**: Compares two configs with redacted field-level diffs and produces prioritized troubleshooting checklists from optional error hints.
  **差异对比与诊断清单**：输出脱敏后的配置差异，并结合错误提示生成按优先级排序的排查清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_config` | Validate MCP server config JSON/object across transports and safety rules. |
| `normalize_config` | Normalize MCP config to `canonical`, `claude_desktop`, `vscode`, or `cursor` format. |
| `redact_config` | Produce a redacted shareable copy of an MCP config. |
| `diff_configs` | Compare two MCP configs and emit redacted field-level differences. |
| `diagnose_checklist` | Generate a prioritized troubleshooting checklist with optional error hint matching. |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_config_doctor --list-tools
python -m src.mcp_config_doctor --tool validate_config --args '{"config": {"mcpServers": {"docs": {"url": "https://api.example.com/mcp", "transport": "streamable_http"}}}}'
```

## Python API Example / Python 调用示例

```python
from src.mcp_config_doctor import handle_tool

cfg = {"mcpServers": {"demo": {"command": "python", "args": ["-m", "demo_mcp"]}}}
out = handle_tool("validate_config", {"config": cfg})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
