---
name: superai-desktop-control
description: Clean-room declarative GUI macro compiler with HiDPI coordinate mapping, sensitive-window safety guardrails, and dry-run audit simulation.
license: MIT
category: workflow-automation
---

# SuperAI Desktop Control / SuperAI 桌面自动化操控编排器

## When to Use / 触发场景

桌面自动化规划、坐标 DPI 换算、GUI 宏校验、高危快捷键与敏感窗口拦截

## CLI & Tool Dispatch / 调用规范

List available tool schemas:

```bash
python -m src.desktop_control --list-tools
```

Execute a tool action with JSON arguments:

```bash
python -m src.desktop_control --tool <tool_name> --args '{}'
```

## Safety & Clean-Room Boundaries / 安全边界

- 100% pure Python standard library (`Python 3.11+`), zero third-party telemetry or hidden network calls.
- Compatible with **SuperAI**, **MCP**, and **SKILL.md** workflows under the **MIT License**.
