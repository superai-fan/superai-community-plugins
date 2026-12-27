# JSON Schema Fixture Generator / JSON Schema 确定性测试夹具生成器

Pure-Python 3.12 stdlib offline JSON Schema test-fixture generator producing valid, minimal, boundary, and negative payloads.
纯 Python 3.12 标准库离线 JSON Schema 测试夹具生成器，支持合法、最小、边界及定向负向用例生成。

- Homepage: <https://superai.fan/plugins/json-fixture-gen>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Valid & Minimal Synthesis**: Generates reproducible seeded JSON instances honoring `type`, `required`, `properties`, `items`, `enum`, `const`, `default`, `format`, and local `$ref`.
  **合法与最小样本**：按固定种子生成满足类型、必填、枚举、格式与本地 `$ref` 的样本。
- **Boundary Payloads**: Produces paired `min` and `max` boundary objects respecting `minimum`/`maximum`, `minLength`/`maxLength`, and `minItems`/`maxItems`.
  **极值边界用例**：自动构造上下限数值、字符串长度与数组长度边界数据。
- **Negative Case Generator**: Emits targeted invalid mutations (missing required keys, wrong types, out-of-range numbers, invalid enums, extra disallowed properties).
  **定向负向用例**：构造缺失必填、类型错误、越界、非法枚举与多余字段等负向测试集。
- **Built-in Subset Validator**: Validates generated or caller-provided instances against the schema offline.
  **内置离线校验器**：无需第三方依赖即可验证样本是否符合 Schema。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_valid` | Generate one or more deterministic valid instances from a JSON Schema. |
| `generate_minimal` | Generate a minimal instance containing only required properties. |
| `generate_boundaries` | Generate lower and upper boundary test payloads. |
| `generate_negatives` | Generate targeted invalid payloads with mutation descriptions. |
| `validate_instance` | Validate a JSON instance against a JSON Schema subset offline. |

## CLI Usage / 命令行用法

```bash
python -m src.json_fixture_gen --list-tools
python -m src.json_fixture_gen --tool generate_minimal --args '{"schema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}}}}'
```

## Python API Example / Python 调用示例

```python
from src.json_fixture_gen import handle_tool

out = handle_tool("generate_valid", {"schema": {"type": "object", "required": ["name"], "properties": {"name": {"type": "string", "minLength": 3}}}, "seed": 7})
print(out["ok"], out["result"]["instances"][0])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
