# Multi-Step Form & Onboarding Flow Linter (`superai-wizard-flow-lint`)

## English

Pure Python 3.12 standard-library MCP plugin for validating multi-step UI wizard and onboarding state graphs, balancing per-step field load, enumerating user journeys, and exporting Mermaid flowcharts.

### Tools

- `validate_wizard_graph`: Detect duplicate step IDs, missing targets, unreachable steps, dead ends, cycles, and missing back-navigation support.
- `analyze_step_balance`: Measure field-load distribution, overloaded steps, completion-time estimates, and progress-bar variance between shortest and longest journeys.
- `enumerate_wizard_paths`: List acyclic user paths from the start step to terminal steps with step counts and estimated durations.
- `render_wizard_mermaid`: Export a `flowchart TD` Mermaid diagram representing wizard transitions, branch conditions, and terminal states.

### CLI Usage

```bash
python -m src.wizard_flow_lint --list-tools
python -m src.wizard_flow_lint --tool validate_wizard_graph --args '{"start":"account","steps":[{"id":"account","title":"Account","fields":3,"next":"done"},{"id":"done","title":"Finish","terminal":true}]}'
python -m src.wizard_flow_lint --tool analyze_step_balance --args '{"start":"s1","steps":[{"id":"s1","title":"Step 1","fields":2,"next":"s2"},{"id":"s2","title":"Step 2","fields":9,"terminal":true}]}'
python -m src.wizard_flow_lint --tool enumerate_wizard_paths --args '{"start":"s1","steps":[{"id":"s1","title":"Start","branches":[{"label":"Pro","target":"pro"},{"label":"Free","target":"done"}]},{"id":"pro","title":"Billing","next":"done"},{"id":"done","title":"Done","terminal":true}]}'
python -m src.wizard_flow_lint --tool render_wizard_mermaid --args '{"start":"s1","steps":[{"id":"s1","title":"Start","next":"done"},{"id":"done","title":"Done","terminal":true}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的多步向导与引导流程审计器，零外部依赖、零网络请求。

### 工具列表

- `validate_wizard_graph`：检查重复节点、无效跳转目标、不可达步骤、死胡同、循环路径及缺少返回按钮等问题。
- `analyze_step_balance`：评估每步字段负载、过高步骤告警、总耗时估算以及最短/最长路径间的进度条误差。
- `enumerate_wizard_paths`：枚举从起点到终点的无环用户路径与耗时统计。
- `render_wizard_mermaid`：生成 `flowchart TD` 格式的 Mermaid 状态流程图。

### 命令行用法

```bash
python -m src.wizard_flow_lint --list-tools
python -m src.wizard_flow_lint --tool render_wizard_mermaid --args '{"start":"intro","steps":[{"id":"intro","title":"开始","next":"done"},{"id":"done","title":"完成","terminal":true}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
