# CIS Benchmark Hardening Auditor / CIS 基准加固审计器

Offline CIS-benchmark-style hardening checklist, weighted scorer, drift detector, and remediation planner across Linux, container, database, and cloud configuration dictionaries. Pure Python 3.12 stdlib, zero network calls.

基于纯 Python 3.12 标准库的离线 CIS 基准加固清单与加权评分工具，覆盖 Linux、容器、数据库与云配置，支持基线漂移检测与修复计划生成，零网络调用。

## Features / 核心功能

- **Multi-Profile Controls**: Built-in controls for `linux`, `container`, `database`, and `cloud` profiles with L1/L2 levels and severity weights.
- **Weighted Hardening Score**: Evaluate config dicts into pass/fail/not-applicable results, level breakdown, and normalized 0-100 score.
- **Drift Detection**: Diff baseline and current hardening snapshots to flag regressions, improvements, and unchanged failures.
- **Remediation Roadmap**: Group failed controls into prioritized phases with effort estimates and projected score gain.
- **Custom Control Overlay**: List built-in controls or supply custom control predicates safely via declarative operators.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_controls` | List built-in CIS-style controls by profile or level / 按配置域与等级列出基准控制项 |
| `score_config` | Score a config dict against profile controls / 对配置字典执行加权基准评分 |
| `diff_hardening_drift` | Compare baseline and current configs for drift / 对比基线与当前配置的加固漂移 |
| `plan_remediation` | Generate prioritized remediation phases and score gain / 生成分级修复计划与预期提分 |
| `evaluate_fleet` | Aggregate compliance scores across multiple assets / 汇总多资产合规评分与短板项 |

## CLI Usage / 命令行用法

```bash
python -m src.audit_cis_bench --list-tools
python -m src.audit_cis_bench --tool list_controls --args '{"profile":"container"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "score_config",
    {
        "profile": "container",
        "config": {"run_as_non_root": True, "read_only_root_fs": True, "privileged": False},
    },
)
print(res["ok"], res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
