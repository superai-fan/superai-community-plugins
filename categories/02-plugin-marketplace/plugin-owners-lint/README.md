# Plugin Owners Lint / 插件维护者归属审计器

Multi-plugin `CODEOWNERS` and maintainer coverage auditor. Pure Python 3.12 standard library, zero network calls.

多插件 `CODEOWNERS` 与维护者覆盖率及巴士因子审计器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Parse `CODEOWNERS` rules with standard last-match-wins glob semantics, comments, and team vs individual handles.
- Audit plugin paths to detect unowned entries, single-maintainer bottlenecks, and inactive owners.
- Route pull-request reviews for changed files with owner deduplication and quorum checks.
- Compute maintainer workload, category concentration, and bus-factor statistics.
- Render structured Markdown ownership audit reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_codeowners_rules` | Parse `CODEOWNERS` text into structured ownership rules. | 将 `CODEOWNERS` 文本解析为结构化归属规则。 |
| `audit_plugin_ownership` | Flag unowned, single-owner, or inactive-owner plugin paths. | 检测无主、单维护者或含失活维护者的插件路径。 |
| `route_review_request` | Resolve required reviewers for a batch of changed files. | 根据变更文件列表计算必需评审人与法定人数。 |
| `compute_bus_factor_stats` | Measure owner workload distribution and SPOF ratios. | 统计维护者负载分布与单点故障占比。 |
| `render_ownership_report` | Render a Markdown ownership coverage and bus-factor report. | 输出 Markdown 格式的归属覆盖与巴士因子报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_owners_lint --list-tools
python -m src.plugin_owners_lint --tool parse_codeowners_rules --args '{"content": "plugins/alpha/* @team-mkt @alice"}'
```

## Python API / Python 调用示例

```python
from src.plugin_owners_lint import handle_tool

rules = "plugins/sec/* @team-sec @alice\nplugins/mkt/* @bob\n"
res = handle_tool(
    "audit_plugin_ownership",
    {"rules_text": rules, "plugin_paths": ["plugins/sec/guard", "plugins/mkt/hub", "plugins/new/x"]},
)
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
