# Workflow Graph Linter / 声明式工作流图检查器

Pure-Python 3.12 stdlib declarative workflow and CI graph linter checking reachability, cycles, timeouts/retries, action pinning, and input/output contracts.
纯 Python 3.12 标准库声明式工作流与 CI 图检查器，覆盖可达性、环依赖、超时重试、动作版本锁定及输入输出契约检查。

- Homepage: <https://superai.fan/plugins/workflow-lint-check>
- License: MIT

## Features / 核心功能

- **Graph & Cycle Verification**: Detects duplicate step IDs, unknown/circular `needs` references, and unreachable steps from declared entry points.
  **图与环依赖校验**：识别重复步骤 ID、未知或循环 `needs` 依赖及从入口不可达的孤立节点。
- **Reliability Guardrails**: Flags missing `timeout_minutes`, unbounded retries, and missing concurrency settings.
  **可靠性护栏**：检测缺失超时上限、无界重试及缺乏并发控制的风险。
- **Action Pinning Audit**: Classifies `uses` references as full-SHA pinned, floating semver tag, or mutable branch refs (`@main`, `@master`, `@latest`).
  **动作锁定审计**：区分完整 SHA 锁定、浮动版本标签与可变分支引用。
- **I/O Contract Hygiene**: Validates `${{ inputs.* }}` and `${{ steps.*.outputs.* }}` expressions against declared workflow schemas.
  **输入输出契约检查**：校验表达式引用与声明字段是否一致并标出未使用字段。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_workflow` | Run full structural, reliability, pinning, and contract linting on a workflow. |
| `check_graph_reachability` | Analyze roots, sinks, unreachable nodes, topological order, and cycles. |
| `audit_action_pinning` | Inspect `uses` references for mutable branches or floating tags. |
| `check_io_contracts` | Verify declared inputs/outputs against step references. |
| `score_ci_readiness` | Produce a weighted 0–100 CI workflow readiness scorecard. |

## CLI Usage / 命令行用法

```bash
python -m src.workflow_lint_check --list-tools
python -m src.workflow_lint_check --tool lint_workflow --args '{"workflow": {"name": "ci", "steps": [{"id": "test", "uses": "org/test@main"}]}}'
```

## Python API Example / Python 调用示例

```python
from src.workflow_lint_check import handle_tool

wf = {
    "name": "build",
    "steps": [{"id": "lint", "timeout_minutes": 10, "retries": 1, "uses": "org/lint@0123456789abcdef0123456789abcdef01234567"}],
}
out = handle_tool("score_ci_readiness", {"workflow": wf})
print(out["ok"], out["result"]["overall_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
