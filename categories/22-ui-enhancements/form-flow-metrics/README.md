# Form Friction, Field Count & Abandonment Auditor (`superai-form-flow-metrics`)

## English

Pure Python 3.12 standard-library MCP plugin for measuring form friction, cognitive load, required-field ratios, semantic input upgrades, section grouping, and before/after variant comparisons.

### Tools

- `score_form_friction`: Calculate friction score (0–100), abandonment risk band (`low`/`medium`/`high`/`critical`), estimated completion time, and per-field effort weights.
- `suggest_input_upgrades`: Detect generic text inputs or poorly sized selects and suggest semantic HTML5 types, `inputmode`, `autocomplete`, radio groups, or searchable comboboxes.
- `optimize_form_grouping`: Group flat fields into semantic sections (`identity`, `contact`, `address`, `billing`, `preferences`, `details`) with per-section effort estimates.
- `compare_form_variants`: Compare baseline vs revised form designs showing friction delta, time saved, and projected relative completion uplift.

### CLI Usage

```bash
python -m src.form_flow_metrics --list-tools
python -m src.form_flow_metrics --tool score_form_friction --args '{"fields":[{"name":"email","type":"email","required":true},{"name":"phone","type":"text","required":true}]}'
python -m src.form_flow_metrics --tool suggest_input_upgrades --args '{"fields":[{"name":"email","type":"text"},{"name":"country","type":"select","options_count":45}]}'
python -m src.form_flow_metrics --tool optimize_form_grouping --args '{"fields":[{"name":"full_name","type":"text"},{"name":"email","type":"email"},{"name":"card_number","type":"text"}]}'
python -m src.form_flow_metrics --tool compare_form_variants --args '{"before":[{"name":"a","type":"text","required":true},{"name":"b","type":"text","required":true}],"after":[{"name":"a","type":"email","required":true,"autocomplete":"email"}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的表单摩擦力、字段负荷与流失风险审计器，零外部依赖、零网络请求。

### 工具列表

- `score_form_friction`：计算表单摩擦指数（0–100）、流失风险等级、预计完成秒数以及单字段认知负荷明细。
- `suggest_input_upgrades`：识别可优化的通用文本框或下拉框，推荐语义化 HTML5 类型、`inputmode`、`autocomplete`、单选组或可搜索下拉框。
- `optimize_form_grouping`：将扁平字段列表自动归类为语义区块并估算各区块填写耗时。
- `compare_form_variants`：对比改版前后表单方案的摩擦度变化、节省耗时及预估完成率提升。

### 命令行用法

```bash
python -m src.form_flow_metrics --list-tools
python -m src.form_flow_metrics --tool score_form_friction --args '{"fields":[{"name":"email","type":"email","required":true}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
