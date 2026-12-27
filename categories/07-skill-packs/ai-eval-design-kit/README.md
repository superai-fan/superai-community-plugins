# AI Eval Plan Design Skill / AI 评测方案设计技能包

Pure-Python 3.12 stdlib AI evaluation-plan designer covering golden dataset hygiene, offline/online guardrails, human-eval rubrics, latency/cost ceilings, and launch gates.
纯 Python 3.12 标准库实现的 AI 功能评测方案设计与上线门禁技能包。

- Homepage: <https://superai.fan/plugins/ai-eval-design-kit>
- License: MIT

## Features / 核心功能

- **Golden Dataset Audit**: Checks sample size, domain labeling, edge/adversarial coverage, leakage checks, and staleness.
  **黄金数据集审计**：核验样本规模、边界/对抗样本与防泄漏检查。
- **Five-Pillar Plan Audit**: Evaluates golden set, offline metrics, human rubric, latency/cost budgets, and rollback triggers.
  **五支柱方案评审**：量化评测方案完整度。
- **Launch Gate Decision**: Evaluates candidate quality, hallucination, safety, latency, and cost metrics (`go`/`conditional_go`/`no_go`).
  **上线门禁判定**：输出客观放量结论。
- **Task-Specific Checklists**: Tailors requirements for `rag`, `classification`, `extraction`, `generation`, and `agent`.
  **按任务定制清单**：覆盖五大常见 AI 任务场景。
- **Markdown Plan Export**: Generates a shareable AI launch evaluation document.
  **评测方案导出**：输出规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_golden_dataset` | Audit golden evaluation dataset quality and hygiene. |
| `audit_eval_plan` | Audit an AI feature evaluation plan across five pillars. |
| `evaluate_launch_gate` | Emit go/conditional_go/no_go from candidate eval metrics. |
| `build_eval_checklist` | Build a task-specific AI evaluation checklist. |
| `render_eval_plan_md` | Render a Markdown AI evaluation plan and gate report. |

## CLI Usage / 命令行用法

```bash
python -m src.ai_eval_design_kit --list-tools
python -m src.ai_eval_design_kit --tool build_eval_checklist --args '{"task_type": "rag"}'
```

## Python API Example / Python 调用示例

```python
from src.ai_eval_design_kit import handle_tool

out = handle_tool("audit_golden_dataset", {"dataset": {"size": 250, "has_edge_cases": True, "train_overlap_checked": True}})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
