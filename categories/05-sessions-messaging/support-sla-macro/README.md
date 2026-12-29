# Support SLA Macro / 客服SLA升级通知模板

Pure Python 3.12 stdlib customer escalation-notice and apology-draft generator. Builds severity- and tier-matched EN/ZH updates, checks for risky over-promising phrasing, evaluates SLA credit/compensation eligibility flags, and verifies EN/ZH parity.

纯 Python 3.12 标准库实现的客服 SLA 升级通知与致歉草稿生成插件。按严重级别与客户等级生成双语通告、校验过度承诺用语、计算 SLA 赔付资格标记并检查中英文一致性。

## Features / 功能特性

- **Severity & Tier Escalation Drafts / 分级升级通告**: Generates structured English and Chinese notices with next-update cadence based on `sev1`-`sev4` and customer tier.
- **Promise-Safe Language Guard / 过度承诺风控**: Flags absolute guarantees (`100% never again`, `guaranteed fixed forever`, `保证永远不再`) and unauthorized refund promises.
- **Compensation Flag Evaluator / 赔付资格判断**: Evaluates downtime minutes against tier SLA thresholds to emit credit-review flags without making binding promises.
- **EN/ZH Parity Check / 双语一致性校验**: Ensures both language versions preserve the same ticket ID, severity, update interval, and numbers.
- **Bundle Report / 组合输出**: Returns Markdown or JSON bilingual escalation packets.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `generate_escalation_notice` | Build bilingual EN/ZH escalation notice draft / 生成分级双语升级通知草稿 |
| `check_promise_safety` | Flag risky absolute guarantees or refund promises / 检测过度承诺与未经授权赔付表述 |
| `evaluate_compensation_flag` | Check downtime vs SLA threshold for credit review / 评估 SLA 中断时长与赔付复核标记 |
| `check_bilingual_parity` | Verify EN/ZH drafts preserve matching facts & numbers / 校验双语版本关键数字与要素一致 |
| `render_escalation_packet` | Generate full verified EN/ZH escalation packet / 输出完整双语升级通告包 |

## CLI Usage / 命令行用法

```bash
python -m src.support_sla_macro --list-tools
python -m src.support_sla_macro --tool generate_escalation_notice --args '{"severity":"sev1","tier":"enterprise","ticket_id":"INC-404","impact":"checkout API errors"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "evaluate_compensation_flag",
    {"tier": "enterprise", "downtime_min": 55},
)
print(out["result"]["credit_review_required"], out["result"]["suggested_credit_pct"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
