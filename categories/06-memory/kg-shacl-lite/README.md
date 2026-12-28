# SHACL-Lite KG Shape Validator / SHACL轻量图约束校验器

Pure-Python (stdlib only, zero network) SHACL-lite knowledge-graph shape validator enforcing `minCount`, `maxCount`, `datatype`, `class`, `pattern`, `in`, length, and numeric-range constraints over `(s, p, o)` graphs.

纯 Python（仅标准库、零网络）SHACL-lite 知识图谱形状约束校验器，支持在 `(s, p, o)` 三元组图上校验基数、数据类型、类别、正则、枚举、长度与数值区间，并输出结构化违规报告。

## Features / 核心特性

- **W3C SHACL-Lite Constraints**: Validates `minCount`, `maxCount`, `datatype` (`string`/`int`/`float`/`bool`/`number`), `class`, `pattern`, `in`, `minLength`/`maxLength`, and `minInclusive`/`maxInclusive`.
- **Single-Node & Whole-Graph Validation**: Targets nodes via `targetClass` (using `type` / `rdf_type`) or validates a specific focus node directly.
- **Automatic Shape Inference**: Profiles an existing graph to emit starter SHACL-lite NodeShapes with inferred cardinalities and datatypes.
- **Violation Diffing**: Compares baseline vs updated validation reports to spot regressions and resolved items.
- **Shape Coverage Audit**: Reports percentage of graph classes, nodes, and predicates covered by the shape pack.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `validate_graph` | Validate `(s, p, o)` graph against SHACL-lite shapes | 按形状规则校验整张知识图谱 |
| `validate_node` | Validate one focus node against a single shape | 对单个焦点实体执行形状校验 |
| `infer_shapes` | Infer starter NodeShapes from an existing graph | 从现有图谱自动推断形状定义 |
| `diff_reports` | Compare baseline vs new violation reports | 对比新旧校验报告定位回归 |
| `audit_shape_coverage` | Measure node, class, and predicate shape coverage | 评估形状包对图谱的覆盖率 |

## CLI Usage / 命令行用法

```bash
python -m src.kg_shacl_lite --list-tools
python -m src.kg_shacl_lite --tool infer_shapes --args '{"triples":[["u1","type","Person"],["u1","age",30]]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

triples = [["u1", "type", "Person"], ["u1", "age", -5]]
shapes = [{"id": "PersonShape", "targetClass": "Person", "properties": [{"path": "age", "minCount": 1, "minInclusive": 0}]}]
res = handle_tool("validate_graph", {"triples": triples, "shapes": shapes})
print(res["result"]["conforms"], res["result"]["violations"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
