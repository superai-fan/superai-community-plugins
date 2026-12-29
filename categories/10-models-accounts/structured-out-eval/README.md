# Structured Output Evaluator / 结构化输出评测器

Pure-Python 3.12 stdlib grader and drift tracker for evaluating LLM structured outputs (JSON, YAML-lite, and CSV) against target schemas and reference field values.
纯 Python 3.12 标准库离线结构化输出评测与漂移追踪器，用于按目标 Schema 与参考字段评估大模型 JSON、YAML 子集与 CSV 输出。

- Homepage: <https://superai.fan/plugins/structured-out-eval>
- License: MIT

## Features / 核心功能

- **Multi-Format Parsing**: Parses strict/fenced JSON, flat & nested YAML-lite key/value blocks, and CSV tables into normalized Python structures.
  **多格式解析**：支持解析 JSON（含代码块围栏）、YAML 子集与 CSV 表格。
- **Schema & Field Accuracy Grading**: Computes parse success rate, required coverage, enum validity, extra-key rate, type accuracy, and field-level match against expected reference objects.
  **Schema 与字段准确率**：统计解析成功率、必填项覆盖率、枚举合法率、多余键比例及字段精确匹配率。
- **Cross-Run Drift Detection**: Compares baseline vs candidate model runs to detect newly appearing keys, missing keys, type changes, and score regressions.
  **跨轮次漂移检测**：对比基线与候选模型输出，识别新增/缺失字段、类型变化与质量回退。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `grade_output` | Grade a single JSON, YAML-lite, or CSV output against a schema and optional expected values. |
| `evaluate_run` | Evaluate a batch of sample outputs and aggregate parse, enum, extra-key, and accuracy metrics. |
| `detect_schema_drift` | Compare field shapes and types between baseline and candidate output sets. |
| `compare_runs` | Compare two model evaluation runs side-by-side and highlight metric deltas and regressions. |
| `parse_structured` | Parse JSON, YAML-lite, or CSV text into structured records for inspection. |

## CLI Usage / 命令行用法

```bash
python -m src.structured_out_eval --list-tools
python -m src.structured_out_eval --tool grade_output --args '{"raw": "{\"status\": \"ok\", \"score\": 9}", "format": "json", "schema": {"type": "object", "required": ["status"], "properties": {"status": {"type": "string", "enum": ["ok", "fail"]}}}}'
```

## Python API Example / Python 调用示例

```python
from src.structured_out_eval import handle_tool

out = handle_tool(
    "grade_output",
    {"raw": "status: ok\ncount: 3\n", "format": "yaml", "schema": {"type": "object", "required": ["status"]}},
)
print(out["ok"], out["result"]["overall_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
