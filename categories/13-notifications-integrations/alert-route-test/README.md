# Alertmanager-Style Routing Tree Unit Tester (`superai-alert-route-test`)

Pure Python 3.12 standard-library test harness for alert routing trees. Evaluates hierarchical `match`, `match_re`, and `continue` rules, runs declarative assertion suites, validates receiver references, and flags shadowed or unreachable routes.

基于 Python 3.12 纯标准库的告警路由树规则单测与命中仿真器，支持层级 `match`/`match_re`/`continue` 匹配仿真、断言测试集校验以及不可达分支与遮蔽规则审计。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_alert_route` | Route a single alert label set through a routing tree and return matched receivers | 将单条告警标签集送入路由树并返回命中接收组与轨迹 |
| `run_route_test_suite` | Execute a suite of alert-to-receiver unit test assertions with pass/fail diffs | 运行告警路由单元测试断言套件并输出通过/失败明细 |
| `lint_routing_tree` | Validate routing tree syntax, receiver references, regex patterns, and shadowed routes | 审计路由树语法、接收组引用、正则合法性与规则遮蔽 |
| `summarize_route_coverage` | Report which routes and receivers were exercised by a test corpus | 统计测试样本对各路由节点与接收组的覆盖率 |

## CLI Usage / 命令行用法

```bash
python -m src.alert_route_test --list-tools

python -m src.alert_route_test --tool evaluate_alert_route --args '{"labels":{"severity":"critical","team":"payments"},"tree":{"receiver":"default","routes":[{"match":{"severity":"critical"},"receiver":"pager-team"}]}}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
