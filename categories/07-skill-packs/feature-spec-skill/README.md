# Feature Spec & Gherkin Skill / 需求规格与验收技能包

Pure-Python 3.12 stdlib PRD/feature specification scaffolder, Gherkin (`Given`/`When`/`Then`) validator, engineering-readiness scorer, and QA acceptance matrix builder.
纯 Python 3.12 标准库实现的需求规格与 Gherkin 验收标准技能包。

- Homepage: <https://superai.fan/plugins/feature-spec-skill>
- License: MIT

## Features / 核心功能

- **Feature Spec Scaffolding**: Generates structured Markdown specs with problem, goals, non-goals, Gherkin criteria, metrics, and rollout plan.
  **规格模板生成**：快速生成结构齐全的功能规格文档。
- **Gherkin Validator**: Checks `Scenario`, `Given`, `When`, `Then` completeness and flags vague assertions.
  **Gherkin 场景校验**：检测缺失前置/动作/断言与模糊描述。
- **Spec Completeness Audit**: Verifies required sections and counts remaining `TBD`/`TODO` placeholders.
  **规格完整度审计**：自动排查缺失章节与未决占位符。
- **Engineering Readiness Score**: Produces a 0-100 score (`A`-`D`) and verdict (`ready_for_build`/`needs_clarification`/`draft`).
  **研发就绪评分**：判定是否具备进入开发排期条件。
- **Acceptance Matrix**: Exports a Markdown QA traceability table from Gherkin scenarios.
  **验收矩阵导出**：生成可追踪的测试用例表格。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `create_feature_spec` | Scaffold a structured PRD / feature specification Markdown doc. |
| `validate_gherkin` | Validate Given/When/Then acceptance criteria scenarios. |
| `audit_feature_spec` | Audit feature spec Markdown for required sections and placeholders. |
| `score_eng_readiness` | Score engineering readiness (0-100, Grade A-D) with next steps. |
| `render_acceptance_matrix` | Render a Markdown QA traceability table from Gherkin text. |

## CLI Usage / 命令行用法

```bash
python -m src.feature_spec_skill --list-tools
python -m src.feature_spec_skill --tool validate_gherkin --args '{"text": "Scenario: S\nGiven a\nWhen b\nThen c"}'
```

## Python API Example / Python 调用示例

```python
from src.feature_spec_skill import handle_tool

out = handle_tool("create_feature_spec", {"title": "Saved Filters", "owner": "@pm"})
print(out["ok"], len(out["result"]["markdown"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
