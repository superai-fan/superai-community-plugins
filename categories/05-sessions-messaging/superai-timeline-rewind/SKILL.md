---
name: superai-timeline-rewind
description: Clean-room branching turn checkpoint engine supporting immutable state digests, file-digest diffs, and safe timeline rewind planning.
license: MIT
category: sessions-messaging
---

# SuperAI Timeline Rewind / SuperAI 会话时间线回溯引擎

## When to Use / 触发场景

会话时间线回溯、创建检查点、分支回滚规划、前后文件摘要比对

## CLI & Tool Dispatch / 调用规范

List available tool schemas:

```bash
python -m src.timeline_rewind --list-tools
```

Execute a tool action with JSON arguments:

```bash
python -m src.timeline_rewind --tool <tool_name> --args '{}'
```

## Safety & Clean-Room Boundaries / 安全边界

- 100% pure Python standard library (`Python 3.11+`), zero third-party telemetry or hidden network calls.
- Compatible with **SuperAI**, **MCP**, and **SKILL.md** workflows under the **MIT License**.
