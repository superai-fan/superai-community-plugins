---
name: ai-eval-design-kit
description: AI feature evaluation-plan design skill: check golden datasets, offline/online guardrails, human-eval rubrics, latency/cost ceilings, and go/no-go launch criteria. / AI 功能评测方案设计与上线门禁技能包。
---

# AI Eval Plan Design Skill / AI 评测方案设计技能包

Use this skill before launching any AI-powered feature, prompt upgrade, model switch, or RAG pipeline change.
在上线 AI 功能、升级提示词、切换模型或调整 RAG 流水线前使用本技能设计并审核评测方案。

## Five Evaluation Pillars / 五大评测支柱

1. **Golden Dataset**: Representative, leak-checked sample set including edge and adversarial cases.
2. **Offline Metrics**: Automated regression checks (accuracy, groundedness, schema validity, safety pass rate).
3. **Human-Eval Rubric**: Clear rating anchors and blind calibration sample before wide rollout.
4. **Latency & Cost Ceilings**: Explicit `p95` latency and cost-per-1k-call budgets.
5. **Online Guardrails & Rollback**: Shadow/canary monitoring plus objective stop triggers.

## Recommended Workflow / 推荐工作流

1. **Build Checklist (`build_eval_checklist`)**: Tailor eval requirements for `rag`, `classification`, `extraction`, `generation`, or `agent`.
2. **Audit Golden Dataset (`audit_golden_dataset`)**: Verify sample size, edge/adversarial slices, leakage checks, and freshness.
3. **Audit Eval Plan (`audit_eval_plan`)**: Score all five pillars (0-100, Grade `A`-`D`).
4. **Evaluate Launch Gate (`evaluate_launch_gate`)**: Compare candidate metrics against thresholds to emit `go`, `conditional_go`, or `no_go`.
5. **Emit Eval Plan (`render_eval_plan_md`)**: Export a clean Markdown AI launch-evaluation plan.

## Example / 示例

```python
from src.ai_eval_design_kit import handle_tool

out = handle_tool(
    "evaluate_launch_gate",
    {
        "metrics": {"quality_score": 0.91, "hallucination_rate_pct": 1.2, "safety_pass_rate_pct": 99.5, "latency_p95_ms": 1400, "cost_per_1k_usd": 0.8},
        "thresholds": {"min_quality_score": 0.85, "max_hallucination_rate_pct": 2.0, "min_safety_pass_rate_pct": 99.0, "max_latency_p95_ms": 2000, "max_cost_per_1k_usd": 1.5},
    },
)
print(out["result"]["decision"])
```
