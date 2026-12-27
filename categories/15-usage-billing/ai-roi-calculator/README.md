# AI Feature Productivity & Payback Modeler / AI 功能人效收益与回本周期测算器

`superai-ai-roi-calculator` is a pure Python stdlib MCP plugin for quantifying AI initiative economics: productivity hours saved vs. build, inference, and maintenance TCO, returning NPV, payback month, ROI %, and adoption sensitivity tables.

`superai-ai-roi-calculator` 是一个纯 Python 标准库实现的 MCP 插件，用于量化 AI 功能投资收益：对比节省工时价值与一次性建设、推理及运维成本，输出净现值、回本月份、ROI 与敏感性分析。

## Tools / 工具列表

1. **`compute_ai_roi`** — Calculate monthly/total net benefit, ROI %, NPV (at annual discount rate), and exact payback month over a 1–60 month horizon with adoption ramp.
   - 计算考虑采用率爬坡与折现率后的月度现金流、净现值、ROI 与回本月份。
2. **`run_roi_sensitivity`** — Sweep adoption rates and hours-saved multipliers to produce a 2D ROI and payback matrix.
   - 生成采用率与人效提升倍数的二维 ROI 与回本周期敏感性矩阵。
3. **`compare_ai_initiatives`** — Rank multiple candidate AI projects by NPV, ROI %, and payback period under an optional build-budget constraint.
   - 对比多个 AI 候选项目并按 NPV、ROI 与回本周期排序。
4. **`solve_breakeven_adoption`** — Solve the minimum steady-state user adoption rate needed for an AI feature to break even within a target horizon.
   - 反推 AI 功能在目标周期内实现盈亏平衡所需的最低稳态采用率。

## CLI Usage / 命令行用法

```bash
python -m src.ai_roi_calculator --list-tools

python -m src.ai_roi_calculator --tool compute_ai_roi --args '{"users":100,"hours_saved_per_user_month":4,"blended_hourly_rate_usd":60,"build_cost_usd":40000,"monthly_inference_cost_usd":2500,"monthly_maintenance_usd":1500,"horizon_months":12}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided business-case parameters.
