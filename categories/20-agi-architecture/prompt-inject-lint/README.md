# Prompt Injection & Boundary Hygiene Linter / 提示词注入风险与边界卫生审计器

`superai-prompt-inject-lint` is a pure-stdlib defensive MCP plugin for auditing prompt templates and untrusted input snippets for boundary isolation, override patterns, and output-contract hygiene.

本插件为纯 Python 3.12 标准库实现的防御性提示词审计引擎，用于检查模板的分隔符隔离、不可信数据边界、指令覆盖模式与输出约束完整性。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_prompt_template` | Audits a system/user prompt template for raw variable interpolation, missing XML/fence delimiters, missing untrusted-data policy, and weak output contracts. | 审计提示词模板是否存在裸变量拼接、缺少分隔符隔离、缺失不可信数据声明与输出约束不足等风险。 |
| `scan_untrusted_text` | Scans untrusted external text for defensive indicators of instruction-override phrasing, role-swap attempts, delimiter breakouts, and hidden control characters. | 扫描外部不可信文本中的指令覆盖表达、角色切换企图、分隔符逃逸与隐藏控制字符等风险特征。 |
| `harden_template` | Wraps declared untrusted variables in unique XML boundary tags and appends standard defensive instruction-hierarchy clauses. | 为指定的不可信变量添加唯一 XML 边界标签，并自动补充防御性指令优先级声明。 |
| `score_boundary_posture` | Computes an overall defensive hygiene score and release gate verdict across multiple templates in an agent pipeline. | 对智能体流水线中的多个模板综合评估防御边界得分并给出发布门禁结论。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_inject_lint --list-tools
python -m src.prompt_inject_lint --tool audit_prompt_template --args '{"template":"Summarize: {{user_doc}}","untrusted_vars":["user_doc"]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
