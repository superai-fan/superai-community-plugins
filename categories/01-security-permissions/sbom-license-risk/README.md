# SBOM License Obligation & Conflict Analyzer / SBOM 许可证义务与冲突分析器

Offline multi-ecosystem open-source license obligation and compatibility analyzer built with pure Python 3.12 standard library. Evaluates permissive, weak-copyleft, strong-copyleft, and network-copyleft dependencies across `static`, `dynamic`, `internal`, and `saas` distribution models. Zero network calls.

基于纯 Python 3.12 标准库的离线开源许可证义务与冲突分析器，面向静态链接、动态链接、内部使用与 SaaS 网络服务模式评估宽松、弱著佐权、强著佐权及网络著佐权依赖兼容性，零网络调用。

## Features / 核心功能

- **SPDX License Profile Lookup**: Classify common SPDX IDs (`MIT`, `Apache-2.0`, `BSD-3-Clause`, `MPL-2.0`, `LGPL-2.1`, `GPL-2.0`, `GPL-3.0`, `AGPL-3.0`) with patent grant, notice, and source-disclosure obligations.
- **Distribution Risk Matrix**: Score every SBOM component against `static`, `dynamic`, `internal`, or `saas` distribution modes.
- **Pairwise Compatibility Check**: Detect license incompatibilities such as `GPL-2.0-only` combined with `Apache-2.0` or `AGPL-3.0` linked into proprietary releases.
- **Compound Expression Parser**: Handle `OR`/`AND` SPDX dual-license expressions to choose the lowest-risk valid branch.
- **Remediation Matrix**: Produce replacement, isolation, dual-license election, or attribution-notice actions for flagged dependencies.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `lookup_license` | Inspect obligations and class for an SPDX license ID / 查询 SPDX 许可证分类与义务 |
| `check_pair_compatibility` | Check compatibility between two SPDX licenses / 检查一对许可证的兼容性与冲突原因 |
| `analyze_sbom_obligations` | Evaluate SBOM components under a distribution model / 按分发模式评估 SBOM 义务与风险 |
| `evaluate_expression` | Parse `AND`/`OR` SPDX expressions and select best option / 解析复合 SPDX 表达式并择优 |
| `build_remediation_matrix` | Generate remediation plan for conflicted dependencies / 生成冲突依赖的整改方案矩阵 |

## CLI Usage / 命令行用法

```bash
python -m src.sbom_license_risk --list-tools
python -m src.sbom_license_risk --tool check_pair_compatibility --args '{"outbound_license":"MIT","dependency_license":"GPL-3.0-only","distribution":"static"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "analyze_sbom_obligations",
    {
        "distribution": "saas",
        "components": [
            {"name": "core-lib", "license": "MIT"},
            {"name": "search-mod", "license": "AGPL-3.0-only"},
        ],
    },
)
print(res["ok"], res["result"]["overall_risk"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
