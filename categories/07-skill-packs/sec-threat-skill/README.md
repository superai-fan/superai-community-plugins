# Security Design Review Skill / 安全架构评审技能包

Pure-Python 3.12 stdlib OWASP and zero-trust security architecture design-review checklist builder, control coverage scorer, gap auditor, and sign-off memo generator.
纯 Python 3.12 标准库实现的 OWASP 与零信任安全架构设计评审技能包，支持分级控制清单、覆盖率评分、缺失缓解措施识别与签核备忘录生成。

- Homepage: <https://superai.fan/plugins/sec-threat-skill>
- License: MIT

## Features / 核心功能

- **Tiered Control Checklists**: Generates checklists across 6 domains (`authn`, `authz`, `input_validation`, `cryptography`, `logging_monitoring`, `supply_chain`) scaled by exposure and data sensitivity.
  **分级安全控制清单**：按暴露面与数据敏感度自动生成六大控制域检查表。
- **Control Coverage Scoring**: Scores `pass`/`partial`/`missing`/`na` control evaluations with weighted domain rollups and critical blocker tracking.
  **控制覆盖率评分**：输出分域得分、加权总分与关键控制项阻塞提示。
- **Design Gap Audit**: Flags common architecture gaps such as plaintext transport, weak hash usage, missing rate limiting, missing tenant isolation, sensitive logging, and unpinned dependencies.
  **设计缺口扫描**：识别明文传输、弱哈希、缺少限流与租户隔离等常见风险。
- **Sign-Off Gate Evaluation**: Computes `approved`, `conditional_approval`, `changes_required`, or `blocked` with exception expiry validation.
  **安全签核门禁**：结合关键缺口与豁免有效期给出审批结论。
- **Memo Rendering**: Exports a structured Markdown security review sign-off memo.
  **备忘录导出**：生成可直接归档的 Markdown 安全评审签核备忘录。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `build_review_checklist` | Build a tailored OWASP/zero-trust checklist for a system design. |
| `score_control_coverage` | Score declared control statuses across all six security domains. |
| `audit_design_gaps` | Scan architecture metadata/text for missing security mitigations. |
| `evaluate_signoff_gate` | Compute the security review gate decision and exception validity. |
| `render_signoff_memo` | Render a Markdown security architecture sign-off memo. |

## CLI Usage / 命令行用法

```bash
python -m src.sec_threat_skill --list-tools
python -m src.sec_threat_skill --tool build_review_checklist --args '{"exposure": "public", "data_sensitivity": "high"}'
```

## Python API Example / Python 调用示例

```python
from src.sec_threat_skill import handle_tool

out = handle_tool("audit_design_gaps", {"description": "Public API serving PII over plaintext HTTP with md5 tokens"})
print(out["ok"], len(out["result"]["gaps"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
