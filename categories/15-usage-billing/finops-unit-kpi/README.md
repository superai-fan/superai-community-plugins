# Cloud Cost-Per-Order & Unit Metric Engine / 单笔订单与活跃用户云成本度量引擎

`superai-finops-unit-kpi` is a pure Python stdlib MCP plugin for FinOps unit economics: joining cloud/AI spend with business drivers (DAU, orders, API calls), measuring cost elasticity, and flagging unit-cost regressions even when total spend looks normal.

`superai-finops-unit-kpi` 是一个纯 Python 标准库实现的 MCP 插件，用于关联云与 AI 支出和业务量指标（DAU、订单、API 调用），追踪单位成本趋势、支出弹性与效率退化异常。

## Tools / 工具列表

1. **`compute_unit_cost_series`** — Join period spend with driver counts to calculate unit cost (`spend / driver`), period-over-period delta %, and overall efficiency trend.
   - 计算各周期单位成本、环比变动率及整体效率走势。
2. **`calculate_cost_elasticity`** — Estimate percentage change in spend per 1% change in business volume (`slope`, `elasticity`, Pearson `r`) to detect super-linear scaling.
   - 计算业务量每增长 1% 对应的支出增长百分比与相关系数，识别超线性膨胀。
3. **`detect_unit_cost_anomalies`** — Flag periods where unit cost jumps above rolling median by Z-score/percent thresholds.
   - 识别单位成本相对滚动基线显著恶化的异常周期。
4. **`generate_unit_kpi_brief`** — Combine unit cost trends, elasticity, and anomaly checks into an executive FinOps efficiency brief.
   - 一键输出包含效率趋势、弹性评级与异常提示的高管简报。

## CLI Usage / 命令行用法

```bash
python -m src.finops_unit_kpi --list-tools

python -m src.finops_unit_kpi --tool compute_unit_cost_series --args '{"periods":[{"period":"2026-10","spend_usd":1000,"driver_count":5000},{"period":"2026-11","spend_usd":1200,"driver_count":6500}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided spend and business-volume series.
