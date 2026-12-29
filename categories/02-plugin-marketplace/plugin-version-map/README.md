# Plugin Version Map / 插件版本矩阵规划器

Multi-host runtime version-support matrix and LTS planner across SuperAI and MCP releases. Pure Python 3.12 standard library, zero network calls.

面向 SuperAI、MCP 与 SuperAI 多宿主发行版的运行时版本支持矩阵与长支持周期（LTS）规划工具，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Evaluate plugin host compatibility expressions (`>=`, `<=`, `>`, `<`, `==`, `^`, `~`, `*`, `||`) against release tables.
- Detect plugins pinned exclusively to end-of-life (EOL) or soon-to-be-EOL host runtime versions.
- Compute major/minor/patch upgrade gaps between declared upper bounds and the latest LTS host release.
- Build cross-host compatibility matrices (`supported`, `legacy`, `unsupported`) across multiple plugins.
- Render structured Markdown LTS support and host-upgrade roadmap reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_host_support` | Match one plugin's host constraints against a host release table. | 按宿主发行表评估单个插件的版本兼容约束。 |
| `detect_eol_host_deps` | Flag plugins relying only on EOL or expiring host runtimes. | 检测仅依赖已停服或即将停服宿主版本的插件。 |
| `compute_upgrade_gaps` | Measure major/minor/patch distance to the latest LTS release per host. | 计算插件支持上限到最新 LTS 宿主版本的升级跨度。 |
| `build_support_matrix` | Generate a cross-host plugin compatibility matrix summary. | 生成多插件、多宿主的兼容性矩阵汇总。 |
| `render_lts_roadmap` | Render a Markdown LTS lifecycle and upgrade roadmap report. | 输出 Markdown 格式的 LTS 生命周期与升级路线报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_version_map --list-tools
python -m src.plugin_version_map --tool evaluate_host_support --args '{"plugin": {"id": "demo-tool", "host_constraints": {"superai": ">=2.0.0 <3.0.0"}}, "releases": [{"host": "superai", "version": "2.4.0", "status": "lts", "eol_date": "2028-06-30"}]}'
```

## Python API / Python 调用示例

```python
from src.plugin_version_map import handle_tool

res = handle_tool(
    "build_support_matrix",
    {
        "plugins": [
            {"id": "demo-plugin", "host_constraints": {"superai": "^2.0.0", "mcp": ">=1.0.0"}}
        ],
        "releases": [
            {"host": "superai", "version": "2.4.0", "status": "lts", "eol_date": "2028-06-30"},
            {"host": "mcp", "version": "1.2.0", "status": "active", "eol_date": "2027-12-31"},
        ],
        "as_of_date": "2026-12-26",
    },
)
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
