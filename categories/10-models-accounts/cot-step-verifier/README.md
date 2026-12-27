# Reasoning Step Verifier / 推理步骤一致性核验器

Pure-Python 3.12 stdlib auditor for structured reasoning traces: checks arithmetic equations safely via AST, unit consistency, circular duplicate steps, premise references, missing conclusions, and confidence calibration.
纯 Python 3.12 标准库结构化推理步骤核验器，基于安全 AST 检查算术等式、单位一致性、循环重复步骤、前提引用、结论完整性与置信度校准。

- Homepage: <https://superai.fan/plugins/cot-step-verifier>
- License: MIT

## Features / 核心功能

- **Safe AST Arithmetic Check**: Extracts `expr = number` equations inside reasoning steps and verifies them with a restricted arithmetic AST walker.
  **安全 AST 算术核验**：提取推理步骤中的等式并用受限 AST 运算器校验数值正确性。
- **Premise & Reference Validation**: Checks that `depends_on` / premise IDs exist, appear earlier than the citing step, and form no forward or circular references.
  **前提引用校验**：验证步骤引用的前提编号存在、顺序合法且无循环依赖。
- **Unit & Duplicate Detection**: Flags mixed incompatible unit families (e.g., `ms` vs `GB`) on the same claim line and detects repeated/circular reasoning steps via normalized text hashing.
  **单位与重复步骤检测**：标记同式单位混淆与重复/循环推导步骤。
- **Confidence Calibration**: Computes Brier score and Expected Calibration Error (ECE) over `(confidence, correct)` records.
  **置信度校准分析**：计算 Brier 分数、ECE 与过自信/欠自信统计。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `verify_trace` | Audit a structured list of reasoning steps for math, units, references, duplicates, and conclusion. |
| `check_equations` | Extract and verify arithmetic equations from raw text using safe AST math. |
| `audit_calibration` | Compute Brier score, ECE, and overconfidence metrics from `(confidence, correct)` pairs. |
| `detect_circular_steps` | Identify exact/near-duplicate reasoning steps and forward/cyclic premise links. |

## CLI Usage / 命令行用法

```bash
python -m src.cot_step_verifier --list-tools
python -m src.cot_step_verifier --tool check_equations --args '{"text": "Cost is 4 * 25 = 100 and total is 100 + 15 = 120."}'
```

## Python API Example / Python 调用示例

```python
from src.cot_step_verifier import handle_tool

steps = [
    {"id": "s1", "text": "Base price is 20 * 3 = 60."},
    {"id": "s2", "text": "With fee 60 + 5 = 65.", "depends_on": ["s1"], "is_conclusion": True},
]
out = handle_tool("verify_trace", {"steps": steps})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
