# Data Contract Skill Kit / 数据契约技能包

Pure-Python 3.12 stdlib data contract authoring, validation, schema-evolution diffing, maturity scoring, and YAML/Markdown renderer.
纯 Python 3.12 标准库实现的数据契约编写、校验、Schema 演进对比、成熟度评分与 YAML/Markdown 渲染技能包。

- Homepage: <https://superai.fan/plugins/data-contract-kit>
- License: MIT

## Features / 核心功能

- **Contract Authoring**: Generates canonical contract JSON, YAML text, and Markdown summaries with producer/consumer metadata, schema fields, and SLOs.
  **契约生成**：同步输出规范 JSON、YAML 文本与 Markdown 摘要。
- **Validation**: Checks SemVer format, valid field types, unique key existence, consumer lists, PII tags, and SLO bounds.
  **契约校验**：校验版本号、字段类型、主键唯一性、消费方与 SLO 合理性。
- **Breaking-Change Diff**: Detects removed columns, type changes, nullability tightening, and stricter SLOs; recommends SemVer bumps (`major`/`minor`/`patch`/`none`).
  **演进破坏性检测**：对比新旧版本 Schema 并给出语义化版本升级建议。
- **Maturity Scoring**: Evaluates Level 1-4 maturity (0-100, Grade `A`-`D`) with actionable improvements.
  **成熟度评分**：从权责、字段、SLO、治理与消费方五维度打分。
- **Spec Rendering**: Produces a commit-ready Markdown + YAML contract document.
  **规范文档导出**：生成可直接提交评审的 Markdown + YAML 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `create_contract` | Build a canonical data contract with YAML and Markdown outputs. |
| `validate_contract` | Validate contract metadata, field types, keys, and SLOs. |
| `diff_schema_evolution` | Compare two contract versions for breaking vs non-breaking changes. |
| `score_maturity` | Score contract maturity (0-100, Level 1-4) and list improvements. |
| `render_contract_spec` | Render a clean Markdown + YAML data contract specification. |

## CLI Usage / 命令行用法

```bash
python -m src.data_contract_kit --list-tools
python -m src.data_contract_kit --tool validate_contract --args '{"contract": {"name": "orders", "version": "1.0.0", "owner": "@data", "fields": [{"name": "id", "type": "string", "required": true, "unique": true}]}}'
```

## Python API Example / Python 调用示例

```python
from src.data_contract_kit import handle_tool

out = handle_tool(
    "diff_schema_evolution",
    {
        "old_contract": {"fields": [{"name": "id", "type": "string", "required": True}]},
        "new_contract": {"fields": [{"name": "id", "type": "integer", "required": True}]},
    },
)
print(out["ok"], out["result"]["semver_bump"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
