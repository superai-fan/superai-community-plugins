# Sensitive Data Classification Tagger / 敏感数据分级分类标签器

Pure-Python 3.12 stdlib offline schema and sample sensitive-data classifier and control advisor.
纯 Python 3.12 标准库离线表结构与样本数据敏感分级标签及合规控制建议插件。

- Homepage: <https://superai.fan/plugins/data-class-tagger>
- License: MIT

## Features / 核心功能

- **6-Tier Classification**: Tags fields into `public`, `internal`, `confidential`, `pii`, `phi`, and `pci` using column-name taxonomy and optional sample-value regex/Luhn heuristics.
  **六级敏感分类**：结合字段名特征与样本值正则/Luhn 校验，标注公开、内部、机密、PII、PHI 与 PCI 等级。
- **Control Recommendations**: Maps each sensitivity tier to encryption-at-rest, TLS, masking, RBAC, audit logging, and maximum retention controls.
  **分级安全控制建议**：按敏感级别自动匹配静态加密、脱敏、访问控制、审计日志与保留周期建议。
- **Compliance Matrix Export**: Produces JSON and Markdown classification matrices across multiple tables/datasets.
  **合规矩阵导出**：汇总多表分级分布并导出 JSON / Markdown 合规矩阵。
- **Classification Drift Diffing**: Compares before/after schema classifications to highlight newly introduced or upgraded sensitive fields.
  **分级漂移对比**：识别新增或升级为更高敏感等级的字段。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `classify_schema` | Classify table/column schema entries into sensitivity tiers with reasons. |
| `scan_sample_records` | Infer column sensitivity from sample JSON record values + column names. |
| `recommend_controls` | Return encryption, masking, retention, and logging controls per tier. |
| `build_compliance_matrix` | Generate a multi-table JSON + Markdown compliance matrix. |
| `diff_classifications` | Compare before/after field classification maps for sensitivity escalations. |

## CLI Usage / 命令行用法

```bash
python -m src.data_class_tagger --list-tools
python -m src.data_class_tagger --tool recommend_controls --args '{"tier": "pci"}'
```

## Python API Example / Python 调用示例

```python
from src.data_class_tagger import handle_tool

out = handle_tool("classify_schema", {
    "columns": [{"name": "email"}, {"name": "diagnosis_code"}, {"name": "card_number"}, {"name": "sku"}]
})
print(out["ok"], out["result"]["tier_counts"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
