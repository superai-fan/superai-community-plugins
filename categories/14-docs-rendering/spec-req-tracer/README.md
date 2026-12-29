# PRD-to-Test Requirement Traceability Matrix / 需求到测试用例追溯矩阵引擎

**Plugin ID:** `superai-spec-req-tracer`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library Requirements Traceability Matrix (RTM) engine: links PRD requirements to design sections, API endpoints, and pytest test IDs; audits coverage gaps, P0/P1 risks, and orphan artifacts pointing to unknown requirements; and renders Markdown or zero-CDN self-contained HTML traceability matrix reports.

纯 Python 3.12 标准库实现的需求追溯矩阵（RTM）引擎，支持将 PRD 需求与设计章节、API 端点及测试 ID 建立双向追溯，审计未覆盖需求、高优先级缺口与孤儿产物，并渲染 Markdown 或零外链 HTML 追溯矩阵报告。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_trace_matrix` | Link requirements to design, API, and test artifacts with coverage statuses. | 关联需求、设计章节、API 端点与测试 ID，计算覆盖状态。 |
| `audit_trace_gaps` | Report uncovered P0/P1/P2 requirements and orphan artifacts. | 报告未覆盖需求、高优先级风险缺口与孤儿产物。 |
| `render_matrix_markdown` | Render the traceability matrix and metrics as concise Markdown. | 将追溯矩阵与覆盖率指标渲染为简洁的 Markdown 表格。 |
| `render_matrix_html` | Render a zero-CDN self-contained HTML traceability matrix report. | 渲染含 KPI 卡片与彩色覆盖徽章的零外链 HTML 追溯矩阵报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.spec_req_tracer --list-tools

python -m src.spec_req_tracer --tool build_trace_matrix --args '{"requirements":[{"id":"REQ-1","title":"Login","priority":"P0"}],"tests":[{"id":"test_login","req_ids":["REQ-1"]}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
