# QA Test Strategy Skill Kit / 测试策略规划技能包

Pure-Python 3.12 stdlib release QA test-strategy planner covering test-pyramid evaluation, risk-based matrices, coverage/flake gate checks, and Markdown test plans.
纯 Python 3.12 标准库实现的发布 QA 测试策略与质量门禁规划技能包。

- Homepage: <https://superai.fan/plugins/test-strategy-kit>
- License: MIT

## Features / 核心功能

- **Test Pyramid Evaluator**: Measures `unit`/`integration`/`contract`/`e2e` ratios and flags inverted "ice-cream cone" suites.
  **测试金字塔评估**：识别倒金字塔反模式并计算配比得分。
- **Risk-Based Test Matrix**: Prioritizes components and maps required test layers per risk level.
  **风险驱动测试矩阵**：按风险分级分配测试深度。
- **Quality Gate Evaluator**: Checks coverage, patch coverage, flake rate, open SEV1 bugs, and contract/smoke gates (`go`/`conditional_go`/`no_go`).
  **质量门禁判定**：输出清晰发布决策结论。
- **Target Mix Planner**: Recommends balanced test allocations for a given sprint/release target.
  **测试配比规划**：按风险等级建议各层用例数量。
- **Markdown Test Plan Export**: Produces a structured, review-ready release QA test plan.
  **测试计划导出**：输出规范 Markdown 文档。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_test_pyramid` | Analyze unit/integration/contract/e2e balance and shape. |
| `build_risk_matrix` | Map components to risk tiers and recommended test layers. |
| `evaluate_qa_gates` | Evaluate coverage, flake rate, and critical-bug release gates. |
| `plan_test_mix` | Recommend balanced test counts by risk tier and total budget. |
| `render_test_plan` | Render a complete Markdown release QA test-strategy plan. |

## CLI Usage / 命令行用法

```bash
python -m src.test_strategy_kit --list-tools
python -m src.test_strategy_kit --tool evaluate_test_pyramid --args '{"counts": {"unit": 100, "integration": 30, "contract": 15, "e2e": 8}}'
```

## Python API Example / Python 调用示例

```python
from src.test_strategy_kit import handle_tool

out = handle_tool("evaluate_qa_gates", {"metrics": {"unit_coverage_pct": 85, "patch_coverage_pct": 90, "flake_rate_pct": 0.5, "open_sev1_bugs": 0, "contract_tests_passed": True, "e2e_smoke_passed": True}})
print(out["ok"], out["result"]["decision"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
