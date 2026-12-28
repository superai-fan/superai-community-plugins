# Plugin SBOM Merger / 插件目录SBOM聚合器

Cross-plugin registry CycloneDX-lite inventory aggregator. Pure Python 3.12 standard library, zero network calls.

跨插件注册表 CycloneDX 精简版物料清单（SBOM）聚合器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Merge plugin manifests and stdlib/dependency declarations into a deterministic CycloneDX-lite 1.5 catalog SBOM.
- Diff baseline vs updated SBOM snapshots for added, removed, version-changed, and license-changed components.
- Summarize license distribution and flag missing or non-allowlisted licenses.
- Trace which plugins use any specific stdlib or library component.
- Render structured Markdown catalog SBOM summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `merge_catalog_sbom` | Merge plugin records into a unified CycloneDX-lite SBOM. | 将多插件记录合并为统一 CycloneDX 精简 SBOM。 |
| `diff_sbom_snapshots` | Diff two catalog SBOM snapshots for inventory drift. | 对比两个 SBOM 快照的组件增删与变更差异。 |
| `summarize_license_mix` | Audit license mix against an optional allowlist. | 按协议白名单统计并核查许可证分布。 |
| `trace_component_usage` | Find all plugins referencing a given module or library. | 反查引用指定模块或依赖的全部插件。 |
| `render_sbom_summary` | Render a Markdown catalog SBOM overview report. | 输出 Markdown 格式的目录 SBOM 汇总报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_sbom_merge --list-tools
python -m src.plugin_sbom_merge --tool merge_catalog_sbom --args '{"plugins": [{"slug": "demo", "version": "1.0.0", "license": "MIT", "dependencies": ["json", "math"]}]}'
```

## Python API / Python 调用示例

```python
from src.plugin_sbom_merge import handle_tool

res = handle_tool(
    "merge_catalog_sbom",
    {"plugins": [{"slug": "alpha", "version": "1.0.0", "license": "MIT", "dependencies": ["ast", "json"]}]},
)
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
