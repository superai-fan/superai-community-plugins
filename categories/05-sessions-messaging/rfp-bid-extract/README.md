# RFP Bid Extract / 招标需求与应标矩阵提取

Pure Python 3.12 stdlib RFP/RFI requirement extractor and compliance matrix builder. Classifies normative RFC-style clauses (`MUST`, `SHOULD`, `MAY`, `必须`, `应当`, `可选`), links section references, routes domain owners, and computes bid-readiness scores.

纯 Python 3.12 标准库实现的 RFP/RFI 招标需求提取与应标矩阵工具。识别强制/建议/可选条款（MUST/SHOULD/MAY）、关联章节编号、自动指派领域负责人并评估应标就绪度。

## Features / 功能特性

- **Normative Requirement Extraction / 规范条款提取**: Parses numbered sections and classifies bilingual `MUST`/`SHALL`, `SHOULD`, and `MAY` obligations.
- **Compliance Matrix Builder / 应标矩阵构建**: Merges extracted requirements with team responses (`comply`/`partial`/`gap`) and suggests domain owners (Security, Legal, Ops, Product).
- **Gap & Dealbreaker Detection / 缺口与否决项识别**: Highlights unaddressed `MUST` requirements that block compliant submission.
- **Bid-Readiness Scoring / 投标就绪度评分**: Computes weighted readiness (0-100) and `go`, `conditional_go`, or `no_go` verdicts.
- **Report Rendering / 报告渲染**: Outputs Markdown compliance tables or structured JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_rfp_requirements` | Parse MUST/SHOULD/MAY clauses with section refs / 提取条款等级与章节编号 |
| `build_compliance_matrix` | Map requirements to statuses and suggested owners / 构建合规状态与负责人矩阵 |
| `detect_submission_gaps` | Flag unaddressed mandatory requirements and unassigned rows / 识别必选缺口与未指派项 |
| `score_bid_readiness` | Compute weighted bid score and go/no-go verdict / 计算投标就绪度与决策结论 |
| `render_rfp_matrix_report` | Render Markdown matrix or JSON report / 输出 Markdown 或 JSON 矩阵报告 |

## CLI Usage / 命令行用法

```bash
python -m src.rfp_bid_extract --list-tools
python -m src.rfp_bid_extract --tool extract_rfp_requirements --args '{"text":"2.1 Security: Vendor MUST support SSO.\n2.2 SLA: System SHOULD keep 99.9% uptime."}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "build_compliance_matrix",
    {
        "text": "1.1 Vendor MUST encrypt data at rest.\n1.2 Vendor MAY offer custom themes.",
        "responses": {"1.1": {"status": "comply", "note": "AES-256 enabled"}},
    },
)
print(out["result"]["matrix"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
