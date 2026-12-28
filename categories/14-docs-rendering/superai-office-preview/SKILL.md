---
name: superai-office-preview
description: Zero-dependency pure-stdlib read-only parser for DOCX, XLSX, PPTX, and CSV files with Markdown rendering and VBA macro detection.
license: MIT
category: docs-rendering
---

# SuperAI Office Preview / SuperAI Office 文档只读预览器

## When to Use / 触发场景

Office 文档只读预览、DOCX/XLSX/PPTX 内容提取、宏病毒与外链预检

## CLI & Tool Dispatch / 调用规范

List available tool schemas:

```bash
python -m src.office_preview --list-tools
```

Execute a tool action with JSON arguments:

```bash
python -m src.office_preview --tool <tool_name> --args '{}'
```

## Safety & Clean-Room Boundaries / 安全边界

- 100% pure Python standard library (`Python 3.11+`), zero third-party telemetry or hidden network calls.
- Compatible with **SuperAI**, **MCP**, and **SKILL.md** workflows under the **MIT License**.
