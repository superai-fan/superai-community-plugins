---
name: superai-persistent-terminal
description: Clean-room workspace terminal state tracker with dangerous-command guards, sensitive environment redaction, and shell-free argv execution.
license: MIT
category: dev-runtime
---

# SuperAI Persistent Terminal / SuperAI 持久化终端会话管理器

## When to Use / 触发场景

持久化终端管理、高危命令预检、环境变量脱敏快照、安全命令行执行

## CLI & Tool Dispatch / 调用规范

List available tool schemas:

```bash
python -m src.persistent_terminal --list-tools
```

Execute a tool action with JSON arguments:

```bash
python -m src.persistent_terminal --tool <tool_name> --args '{}'
```

## Safety & Clean-Room Boundaries / 安全边界

- 100% pure Python standard library (`Python 3.11+`), zero third-party telemetry or hidden network calls.
- Compatible with **SuperAI**, **MCP**, and **SKILL.md** workflows under the **MIT License**.
