# Idle Environment & Off-Hours Savings Lab (`finops-idle-audit`)

Bilingual FinOps audit plugin quantifying off-hours compute savings from automatically sleeping non-production environments during nights, weekends, and annual holidays, with payback calculation and phased rollout plans.

非工作时段休眠与闲置环境省费审计器：针对开发、测试、预发及沙箱环境，按工作时段、周末与法定节假日排班测算自动休眠可节省的算力成本、实施回本天数与分批执行清单。

## Tools / 工具列表

1. **`audit_idle_savings`** (`审计非工作时段自动休眠省费空间`): Computes always-on vs scheduled monthly/annual spend, sleep-eligible hours, non-sleepable storage/network floor, and savings percentage per environment.
2. **`compare_sleep_schedules`** (`对比不同休眠排班策略收益`): Evaluates candidate business-hour schedules (e.g., `strict_9to6`, `extended_8to8`, `weekday_only_24h`) across a fleet of environments.
3. **`calculate_automation_payback`** (`测算自动化启停方案回本天数`): Combines one-time scripting/platform effort, monthly maintenance, and fleet savings to determine break-even payback days and 12-month ROI.
4. **`build_rollout_wave_plan`** (`生成分批休眠落地波次计划`): Prioritizes non-production environments into quick-win, standard, and manual-review waves while protecting `prod` environments from automated shutdowns.

## CLI Usage / 命令行用法

```bash
python -m src.finops_idle_audit --list-tools
python -m src.finops_idle_audit --tool audit_idle_savings --args '{"environments":[{"env_id":"dev-api","tier":"dev","monthly_compute_usd":1200,"monthly_storage_usd":150}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
