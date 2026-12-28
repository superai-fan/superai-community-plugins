# Impact-Urgency Severity Matrix Classifier (`superai-incident-sev-matrix`)

Pure Python 3.12 standard-library classifier for SRE/ITIL incident triage. Maps impact and urgency tiers onto a deterministic SEV1–SEV4 matrix with safety overrides (data loss, security, revenue, no workaround), generates escalation trees, and renders bilingual Markdown matrix documentation.

基于 Python 3.12 纯标准库的故障影响面与紧急度定级矩阵分类器，支持 SEV1–SEV4 确定性判定、风险兜底升级、升级树生成及双语 Markdown 矩阵输出。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `classify_impact_urgency` | Classify an incident into SEV1–SEV4 from impact, urgency, and risk overrides | 按影响面、紧急度与风险兜底条件判定 SEV1–SEV4 等级 |
| `build_escalation_tree` | Emit ordered escalation tiers, timeout hops, and response SLAs for a severity | 生成某严重级别对应的分级升级树、超时跳转与 SLA 目标 |
| `batch_classify_incidents` | Triage a batch of incidents and report severity counts and escalation volume | 批量定级多条故障工单并汇总等级分布与需升级数量 |
| `render_matrix_markdown` | Render the complete bilingual impact-by-urgency severity matrix in Markdown | 导出完整的中英文影响面×紧急度定级矩阵 Markdown 表 |

## CLI Usage / 命令行用法

```bash
python -m src.incident_sev_matrix --list-tools

python -m src.incident_sev_matrix --tool classify_impact_urgency --args '{"title":"Payment gateway error","impact":"high","urgency":"high","revenue_impact":true}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
