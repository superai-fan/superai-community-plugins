# API Design Review Skill / API 设计评审技能包

Pure-Python 3.12 stdlib REST/RPC API linter, convention auditor, maturity scorer, and OpenAPI 3.1.0 skeleton generator.
纯 Python 3.12 标准库实现的 REST/RPC API 设计评审、规范审计、成熟度评分与 OpenAPI 3.1.0 骨架生成技能包。

- Homepage: <https://superai.fan/plugins/api-design-skill>
- License: MIT

## Features / 核心功能

- **Path Linting**: Detects verb leaks, singular collection nouns, casing drift, excessive nesting depth, trailing slashes, inconsistent param styles, and missing version prefixes.
  **路径规范检查**：识别动词泄漏、单数资源名、命名风格混用、过深嵌套、尾斜杠、参数语法与版本前缀问题。
- **Convention Validation**: Checks HTTP method/status semantics, pagination consistency (`cursor` vs `page` vs `offset`), and error envelope schemas (RFC 9457 Problem Details or structured error envelopes).
  **协议规范校验**：检查方法与状态码匹配、分页风格一致性及错误响应信封。
- **REST Maturity Scoring**: Evaluates Richardson Maturity Model (Levels 0-3), naming consistency, and computes an overall 0-100 score (`A`-`D`).
  **REST 成熟度评分**：评估 Richardson 0-3 级成熟度并给出改进优先级。
- **OpenAPI 3.1 Generation**: Converts concise route lines into a valid OpenAPI 3.1.0 specification skeleton with reusable error schemas and pagination parameters.
  **OpenAPI 3.1 骨架生成**：从简洁路由描述生成标准 OpenAPI 3.1.0 JSON 骨架。
- **Combined Review Report**: Produces a single Markdown and JSON review summary ready for design docs and PR reviews.
  **综合评审报告**：输出可直接用于设计评审与 PR 审查的 Markdown 报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_paths` | Lint REST/RPC endpoint paths for nouns, casing, depth, verbs, and versioning. |
| `validate_conventions` | Validate status code semantics, pagination consistency, and error envelopes. |
| `score_maturity` | Score Richardson REST maturity (Levels 0-3) and overall API quality. |
| `generate_openapi` | Generate an OpenAPI 3.1.0 skeleton from concise route specs. |
| `review_api_spec` | Run full end-to-end API review and render a Markdown report. |

## CLI Usage / 命令行用法

```bash
python -m src.api_design_skill --list-tools
python -m src.api_design_skill --tool lint_paths --args '{"routes": ["GET /v1/users", "POST /v1/createOrder"]}'
```

## Python API Example / Python 调用示例

```python
from src.api_design_skill import handle_tool

spec = handle_tool(
    "generate_openapi",
    {
        "title": "Billing API",
        "version": "1.0.0",
        "routes": ["GET /v1/invoices -> List invoices", "POST /v1/invoices -> Create invoice"],
    },
)
print(spec["ok"], spec["result"]["openapi"]["openapi"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
