# Airflow DAG Config Linter (`superai-airflow-dag-lint`)

Pure-stdlib offline linter for Airflow-style Python DAG source files and JSON DAG manifests.

纯标准库离线 Airflow 风格 Python DAG 源码与 JSON 拓扑清单静态审计器。

## Features / 功能特性

- **Python AST DAG Linting / Python DAG 静态审计**: Detects missing `catchup=False`, missing `owner`/`retries`, dynamic `datetime.now()`/`date.today()` start-date traps, and `max_active_runs` gaps without executing user code.
- **JSON DAG Topology Audit / JSON 拓扑审计**: Checks task fan-in/fan-out bottlenecks, cycles, orphan tasks, missing retries/SLA, and schedule conflicts.
- **Dynamic-Date Trap Scanner / 动态时间陷阱扫描**: Flags non-deterministic wall-clock calls inside DAG definitions.
- **Schedule & Backfill Risk Check / 调度与回填风险**: Estimates accidental backfill bursts when `catchup=True` is combined with old `start_date` values.
- **Batch Scorecard / 批量评分**: Scores multiple DAG configs with pass/warn/fail grades and remediation summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_python_dag` | Statically lint Airflow-style Python DAG source | 静态审计 Airflow 风格 Python DAG 源码 |
| `lint_json_dag` | Validate JSON DAG config, graph shape, and SLAs | 校验 JSON DAG 配置、图结构与 SLA |
| `check_fan_shape` | Flag wide fan-in/fan-out bottlenecks and orphans | 检测宽扇入/扇出瓶颈与孤立任务 |
| `estimate_backfill_burst` | Estimate missed-run count for catchup=True DAGs | 估算 catchup=True 时的意外回填数量 |
| `score_dag_batch` | Audit and grade a batch of JSON DAG definitions | 批量审计并评分一组 JSON DAG 定义 |

## CLI Usage / 命令行用法

```text
python -m src.airflow_dag_lint --list-tools
python -m src.airflow_dag_lint --tool lint_json_dag --args '{"dag":{"dag_id":"etl_daily","owner":"data","catchup":false,"retries":2,"tasks":[{"id":"a"}]}}'
```

## Python API Example / Python 调用示例

```python
from airflow_dag_lint import handle_tool

code = """
from datetime import datetime
with DAG("bad_dag", start_date=datetime.now()) as dag:
    t1 = EmptyOperator(task_id="start")
"""
print(handle_tool("lint_python_dag", {"source": code})["result"]["grade"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
