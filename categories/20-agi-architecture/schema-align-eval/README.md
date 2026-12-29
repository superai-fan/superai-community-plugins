# Structured Output JSON-Schema Conformance Lab / 结构化输出 Schema 一致性评测实验室

`superai-schema-align-eval` is a pure-stdlib MCP plugin for batch-grading LLM structured JSON outputs against JSON Schema rules, measuring field-level precision/recall, and classifying conformance errors.

本插件为纯 Python 3.12 标准库实现的结构化输出一致性评测工具，支持批量 Schema 校验、字段级精确率/召回率/F1 计算、错误分类统计以及多模型输出对比。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `grade_conformance` | Batch-checks candidate JSON outputs against a schema, returning pass rate, field-level precision/recall/F1, and error taxonomy. | 批量核验候选 JSON 输出与 Schema 的一致性，输出通过率、字段级精确率/召回率/F1 与错误分类。 |
| `compare_models` | Grades multiple named model output lists against the same schema and ranks them by conformance and F1. | 在同一 Schema 下横向对比多个模型的结构化输出并按通过率与 F1 排名。 |
| `profile_field_errors` | Computes per-field failure rates and most common defect kinds across a batch conformance report. | 统计各字段失败率与高频错误类型，定位易出错的 Schema 字段。 |
| `summarize_schema_strictness` | Audits a JSON Schema's strictness features (required ratio, enums, bounds, `additionalProperties`) for evaluation readiness. | 评估目标 JSON Schema 的严格度（必填比例、枚举、边界约束与额外字段限制）。 |

## CLI Usage / 命令行用法

```bash
python -m src.schema_align_eval --list-tools
python -m src.schema_align_eval --tool grade_conformance --args '{"schema":{"type":"object","required":["ok"],"properties":{"ok":{"type":"boolean"}}},"outputs":[{"id":"1","raw":"{\"ok\":true}"}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
