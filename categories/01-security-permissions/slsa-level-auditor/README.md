# SLSA v1.0 Supply-Chain Level Auditor / SLSA v1.0 供应链等级审计器

Offline SLSA v1.0 build-level (L0-L4) evaluator for CI/CD pipeline specifications. Verifies provenance generation, hosted isolation, hermeticity, reproducibility, and source-review controls with an actionable gap roadmap. Pure Python 3.12 stdlib, zero network calls.

用于 CI/CD 流水线规范的离线 SLSA v1.0 构建等级（L0-L4）评估工具，核验溯源生成、托管隔离、密封构建、可复现性与源码评审控制，并输出升级路线图。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Level Assessment (L0-L4)**: Determine achieved SLSA level and per-requirement pass/fail details across build, provenance, isolation, and source dimensions.
- **Provenance Envelope Verification**: Validate SLSA v1.0 provenance statement fields (`predicateType`, `buildDefinition`, `runDetails`, `subject` digests).
- **Gap Roadmap**: Produce step-by-step remediation tasks to reach any target level with effort tags and blocking dependencies.
- **Multi-Pipeline Comparison**: Compare multiple build pipelines and identify organization-wide supply-chain bottlenecks.
- **Hardened Policy Preset**: Return recommended minimal CI/CD specification for a chosen target SLSA level.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_pipeline_level` | Evaluate achieved SLSA L0-L4 level from pipeline spec / 评估流水线实现的 SLSA 等级 |
| `verify_provenance_statement` | Validate SLSA v1.0 provenance statement structure / 校验 SLSA v1.0 溯源声明结构 |
| `generate_gap_roadmap` | Emit phased upgrade plan to target SLSA level / 生成达成目标等级的差距路线图 |
| `compare_pipelines` | Compare SLSA posture across multiple pipelines / 横向对比多条构建流水线等级 |
| `get_level_requirements` | List requirements and reference spec for a level / 查询指定等级要求与参考规范 |

## CLI Usage / 命令行用法

```bash
python -m src.slsa_level_auditor --list-tools
python -m src.slsa_level_auditor --tool get_level_requirements --args '{"target_level":3}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "evaluate_pipeline_level",
    {
        "spec": {
            "scripted_build": True,
            "provenance_generated": True,
            "provenance_available": True,
            "hosted_build_platform": True,
            "signed_provenance": True,
            "service_generated_provenance": True,
        }
    },
)
print(res["ok"], res["result"]["achieved_level"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
