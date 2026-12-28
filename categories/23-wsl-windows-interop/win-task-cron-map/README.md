# Cron Expression to Scheduled-Task Spec Map (`win-task-cron-map`)

Cron 表达式与计划任务规范双向映射器 — pure Python 3.12 stdlib MCP plugin for cross-OS scheduled task definitions.

## Overview / 简介

`win-task-cron-map` converts bidirectionally between standard 5-field cron expressions (`minute hour dom month dow`) and declarative cross-OS task-scheduler JSON specs (supporting `once`, `daily`, `weekly`, `monthly`, and `interval` triggers). It validates field bounds, explains schedules in plain English, and computes deterministic next-run timestamps offline with zero system scheduler calls.

本插件纯离线运行（零系统调度调用、零子进程），在标准 5 字段 Cron 表达式与声明式跨系统计划任务 JSON 规范之间进行双向映射，校验字段范围、输出可读摘要，并计算确定性的未来运行时间预览。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `cron_to_task_spec` | Convert a 5-field cron expression into a declarative scheduled-task JSON spec with plain summary. | 将 5 字段 Cron 表达式转换为声明式计划任务 JSON 规范与摘要。 |
| `task_spec_to_cron` | Convert a declarative task-scheduler JSON spec back into a canonical 5-field cron expression. | 将声明式计划任务 JSON 规范反向转换为标准 5 字段 Cron 表达式。 |
| `preview_next_runs` | Compute the next N deterministic ISO timestamps matching a 5-field cron expression. | 计算匹配给定 5 字段 Cron 表达式的未来 N 次运行时间戳。 |
| `validate_cron_expr` | Validate a 5-field cron expression and return expanded field sets or syntax errors. | 校验 5 字段 Cron 表达式并返回展开后的字段集合或语法错误。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_task_cron_map --list-tools

python -m src.win_task_cron_map --tool cron_to_task_spec --args '{"cron": "30 9 * * 1-5", "name": "standup-reminder"}'

python -m src.win_task_cron_map --tool task_spec_to_cron --args '{"spec": {"trigger": "weekly", "hour": 9, "minute": 30, "days_of_week": [1, 2, 3, 4, 5]}}'

python -m src.win_task_cron_map --tool preview_next_runs --args '{"cron": "0 8 * * *", "start_iso": "2026-12-26T00:00:00", "count": 3}'

python -m src.win_task_cron_map --tool validate_cron_expr --args '{"cron": "*/15 * * * *"}'
```
