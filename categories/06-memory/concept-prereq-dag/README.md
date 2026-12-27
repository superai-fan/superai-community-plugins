# Concept Prerequisite DAG Planner / 知识前置依赖规划器

Pure-Python (stdlib only, zero network) learning and memory prerequisite DAG planner computing minimal topological study paths, ready/blocked concepts, root-cause knowledge-gap diagnostics, study schedules, and curriculum health audits.

纯 Python（仅标准库、零网络）知识前置依赖有向无环图（DAG）规划器，支持最小拓扑学习路径生成、就绪/阻塞概念分类、根因知识缺口诊断、课时预算排期与课程环路审计。

## Features / 核心特性

- **Minimal Topological Study Paths**: Extracts only unmastered prerequisites required for target concepts and groups them into parallelizable waves.
- **Ready vs Blocked Diagnostics**: Lists concepts ready to learn now versus those waiting on specific missing prerequisites.
- **Root-Cause Gap Finder**: Surfaces weak foundational concepts ranked by downstream impact blast radius.
- **Budget-Packed Study Schedule**: Schedules the topological plan across daily/weekly hour budgets with completion ETA.
- **Curriculum DAG Audit**: Detects cycles, missing prerequisite references, chain depth, and bottleneck concepts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `plan_study_path` | Compute minimal topological study path & hours | 计算目标概念的最小拓扑学习路径 |
| `find_blocked_concepts` | Classify concepts as mastered, ready, or blocked | 识别已掌握、可学与阻塞概念 |
| `diagnose_knowledge_gaps` | Rank root-cause weak concepts by downstream impact | 定位高影响根因知识缺口 |
| `schedule_study_plan` | Pack study sequence into daily/weekly hour budgets | 按日/周学习时长预算排期 |
| `audit_curriculum_dag` | Detect cycles, missing refs & curriculum bottlenecks | 审计课程环路、缺失引用与瓶颈节点 |

## CLI Usage / 命令行用法

```bash
python -m src.concept_prereq_dag --list-tools
python -m src.concept_prereq_dag --tool plan_study_path --args '{"concepts":[{"id":"basics","hours":2},{"id":"graphs","hours":4,"prereqs":["basics"]}],"target_ids":["graphs"]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

concepts = [
    {"id": "arrays", "hours": 2},
    {"id": "trees", "hours": 3, "prereqs": ["arrays"]},
    {"id": "graphs", "hours": 5, "prereqs": ["trees"]},
]
res = handle_tool("plan_study_path", {"concepts": concepts, "mastered_ids": ["arrays"], "target_ids": ["graphs"]})
print(res["result"]["ordered_ids"], res["result"]["total_hours"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
