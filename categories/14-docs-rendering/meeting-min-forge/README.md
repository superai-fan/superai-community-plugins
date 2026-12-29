# Structured Meeting Minutes & Action Compiler / 结构化会议纪要与待办行动编译器

**Plugin ID:** `superai-meeting-min-forge`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library compiler transforming raw bilingual meeting notes into structured records: extracts meeting metadata, decisions, action items (with `@owner` and due dates), and open questions; audits ownerless, undated, and overdue tasks; renders clean Markdown meeting minutes; and groups follow-up reminders by owner.

纯 Python 3.12 标准库实现的会议纪要与待办编译器，从原始中英文会议笔记提取元数据、决议事项、带负责人/截止日期的待办行动与待确认问题，核查无主/缺日期/逾期任务，输出规范 Markdown 纪要及按负责人分组的跟进提醒。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_meeting_notes` | Extract metadata, decisions, actions (`@owner`, due date), and open questions. | 提取会议元数据、决议、待办行动（负责人/日期）与待确认问题。 |
| `audit_action_items` | Flag ownerless, undated, and overdue tasks plus owner load counts. | 标记无主任务、缺失截止日、逾期项并统计负责人负荷。 |
| `render_minutes_markdown` | Render structured meeting minutes as concise Markdown tables. | 将会议纪要、决议与行动项表渲染为简洁 Markdown。 |
| `build_followup_reminders` | Group pending action-item reminders by owner for follow-up. | 按负责人聚合生成待办跟进提醒列表。 |

## CLI Usage / 命令行用法

```bash
python -m src.meeting_min_forge --list-tools

python -m src.meeting_min_forge --tool parse_meeting_notes --args '{"notes":"Meeting: Sprint Sync\nDate: 2026-12-26\nDecision: Ship v2 Friday.\n- [ ] @alice Update docs due 2026-12-30"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
