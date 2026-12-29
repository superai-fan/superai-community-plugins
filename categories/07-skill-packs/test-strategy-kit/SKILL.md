---
name: test-strategy-kit
description: Release QA test-strategy planning skill: balance unit, integration, contract, and e2e test pyramids; map risk-based matrices; set flake/coverage gates; and render structured test plan Markdown. / 发布 QA 测试策略规划技能包。
---

# QA Test Strategy Skill Kit / 测试策略规划技能包

Use this skill when planning release QA coverage, rebalancing slow/flaky test suites, or defining go/no-go quality gates.
在规划发布测试策略、治理测试金字塔倒挂或设定上线质量门禁时使用本技能。

## Test Pyramid Target / 测试金字塔参考配比

| Layer | Target Share | Role |
| --- | --- | --- |
| `unit` | ~65% | Fast deterministic logic & edge-case checks |
| `integration` | ~20% | Component/DB/storage wiring checks |
| `contract` | ~10% | API/event schema compatibility checks |
| `e2e` | ~5% | Critical user-journey smoke verification |

## Recommended Workflow / 推荐工作流

1. **Evaluate Pyramid (`evaluate_test_pyramid`)**: Spot inverted "ice-cream cone" suites over-relying on brittle E2E tests.
2. **Build Risk Matrix (`build_risk_matrix`)**: Rank components by impact × defect likelihood × change frequency and assign recommended test layers.
3. **Plan Target Mix (`plan_test_mix`)**: Allocate planned tests across `unit`/`integration`/`contract`/`e2e` by risk tier.
4. **Evaluate QA Gates (`evaluate_qa_gates`)**: Check coverage, patch coverage, flake rate, open critical bugs, and smoke checks for `go`/`conditional_go`/`no_go`.
5. **Emit Test Plan (`render_test_plan`)**: Export a clean Markdown release test plan ready for QA/eng sign-off.

## Example / 示例

```python
from src.test_strategy_kit import handle_tool

out = handle_tool(
    "evaluate_test_pyramid",
    {"counts": {"unit": 130, "integration": 40, "contract": 20, "e2e": 10}},
)
print(out["result"]["shape"], out["result"]["balance_score"])
```
