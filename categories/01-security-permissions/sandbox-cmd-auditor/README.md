# Sandbox Command Auditor / 沙箱命令审计器

Pure-Python 3.12 stdlib shell command tokenizer and policy auditor for agent sandboxes.
纯 Python 3.12 标准库 Shell 命令分词与策略审计插件，用于智能体沙箱命令风控。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Tokenizer (`tokenize_command`)**: Splits commands across pipes, logical operators, semicolons, and redirections while detecting subshell expansions.
  **命令分词器**：识别管道、逻辑链、分号与重定向，并检测子 Shell 替换。
- **Policy Auditor (`audit_command`)**: Evaluates each segment against risk rules (destructive flags, privilege escalation, download-to-shell pipes, credential paths, obfuscated decoding) plus allowlist/denylist policies.
  **策略审计器**：基于高危参数、提权、下载管道、敏感路径、混淆解码以及白名单/黑名单规则输出 `safe` / `warn` / `block` 判定。
- **Batch Audit (`audit_command_batch`)**: Audits multiple commands and aggregates verdict counts.
  **批量审计**：一次性审计多条命令并汇总统计。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_command` | Tokenize and audit a shell command with allowlist/denylist rules. |
| `tokenize_command` | Parse a shell command into segments, operators, and flags. |
| `audit_command_batch` | Audit a list of shell commands and summarize verdicts. |

## CLI Usage / 命令行用法

```bash
python -m src.sandbox_cmd_auditor --list-tools
python -m src.sandbox_cmd_auditor --tool audit_command --args '{"command": "ls -la"}'
```

## Python API Example / Python 调用示例

```python
from src.sandbox_cmd_auditor import handle_tool

out = handle_tool("audit_command", {"command": "pytest -q", "allowlist": ["pytest", "ls"]})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
