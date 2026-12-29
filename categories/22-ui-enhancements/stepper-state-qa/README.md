# Checkout & Multi-Step Progress State QA (`superai-stepper-state-qa`)

## English

Pure Python 3.12 standard-library MCP plugin for validating linear and non-linear UI stepper state machines, executing deterministic transitions, computing accessible progress metrics, and rendering zero-CDN HTML5 steppers.

### Tools

- `audit_stepper_states`: Validate step uniqueness, state legality, single `current` step, skipped required steps, and linear/non-linear edit-back safety.
- `transition_stepper`: Apply `next`, `back`, `jump`, `skip`, or `complete` transitions honoring linear locks, optional skips, and editable history rules.
- `compute_stepper_progress`: Compute completion percentage, remaining required count, and bilingual EN/ZH screen-reader announcements.
- `render_stepper_html`: Render a semantic zero-CDN `<nav aria-label="Progress"><ol>...</ol></nav>` HTML stepper with `aria-current="step"`.

### CLI Usage

```bash
python -m src.stepper_state_qa --list-tools
python -m src.stepper_state_qa --tool audit_stepper_states --args '{"steps":[{"id":"cart","label":"Cart","state":"complete"},{"id":"ship","label":"Shipping","state":"current"},{"id":"pay","label":"Payment","state":"upcoming"}],"linear":true}'
python -m src.stepper_state_qa --tool transition_stepper --args '{"steps":[{"id":"s1","label":"Step 1","state":"current"},{"id":"s2","label":"Step 2","state":"upcoming"}],"action":"next"}'
python -m src.stepper_state_qa --tool compute_stepper_progress --args '{"steps":[{"id":"s1","label":"A","state":"complete"},{"id":"s2","label":"B","state":"current"}]}'
python -m src.stepper_state_qa --tool render_stepper_html --args '{"steps":[{"id":"s1","label":"Cart","state":"complete"},{"id":"s2","label":"Pay","state":"current"}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的分步流程状态机与校验回退审计器，零外部依赖、零 CDN 资源。

### 工具列表

- `audit_stepper_states`：校验步骤唯一性、状态合法性、唯一当前步骤、必填步骤误跳过及线性回退约束。
- `transition_stepper`：执行 `next`、`back`、`jump`、`skip`、`complete` 状态迁移并返回最新步骤状态。
- `compute_stepper_progress`：计算完成百分比、剩余必填步数及中英双语读屏播报文案。
- `render_stepper_html`：生成零 CDN 的语义化 HTML5 步骤条（含 `aria-current="step"`）。

### 命令行用法

```bash
python -m src.stepper_state_qa --list-tools
python -m src.stepper_state_qa --tool render_stepper_html --args '{"steps":[{"id":"a","label":"确认订单","state":"complete"},{"id":"b","label":"支付","state":"current"}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
