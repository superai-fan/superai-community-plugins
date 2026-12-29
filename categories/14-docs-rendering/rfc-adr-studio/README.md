# RFC & ADR Architecture Decision Studio / RFC 与架构决策记录工坊

**Plugin ID:** `superai-rfc-adr-studio`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library toolkit for managing Architecture Decision Records (ADRs) and Request for Comments (RFCs): validates YAML-like frontmatter and required sections, enforces lifecycle state transitions (`Draft`/`Proposed`/`Accepted`/`Rejected`/`Deprecated`/`Superseded`), generates indexed Markdown catalogs with reference-integrity audits, and renders Mermaid dependency/supersession graphs with cycle detection.

纯 Python 3.12 标准库实现的 ADR/RFC 架构决策管理工具，支持前置元数据与必填章节校验、生命周期状态机流转、跨文档引用一致性审计与目录生成，以及带环检测的 Mermaid 依赖与替代关系图渲染。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_decision_doc` | Validate ADR/RFC frontmatter fields, status, date, and required Markdown sections. | 校验 ADR/RFC 前置元数据、状态值、日期格式及必填章节。 |
| `transition_decision_status` | Validate and apply a lifecycle status transition to a decision record. | 校验并执行架构决策记录的生命周期状态流转。 |
| `build_decision_index` | Generate a Markdown TOC/index and flag dangling or asymmetric cross-references. | 生成决策记录目录索引并检查悬空引用与单向替代冲突。 |
| `render_dependency_mermaid` | Render a Mermaid `flowchart LR` dependency and supersession graph with cycle check. | 渲染 Mermaid 依赖与替代关系图并检测循环依赖。 |

## CLI Usage / 命令行用法

```bash
python -m src.rfc_adr_studio --list-tools

python -m src.rfc_adr_studio --tool validate_decision_doc --args '{"doc_type":"adr","markdown":"---\nid: ADR-001\ntitle: Use PostgreSQL\nstatus: Proposed\ndate: 2026-12-26\n---\n## Context\nNeed ACID.\n## Decision\nAdopt PG.\n## Consequences\nOps setup."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
