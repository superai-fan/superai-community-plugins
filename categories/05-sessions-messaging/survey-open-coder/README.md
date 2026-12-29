# Survey Open Coder / 开放问答编码标记器

Pure Python 3.12 stdlib qualitative codebook tagger for open-ended survey and chat responses. Supports multi-label keyword/regex coding, theme co-occurrence matrices, thematic saturation checks, and inter-coder Cohen's kappa reliability.

纯 Python 3.12 标准库实现的开放式问卷与对话文本定性编码工具。支持多标签编码本打标、主题共现矩阵、理论饱和度检测与双编码员 Cohen Kappa 一致性评估。

## Features / 功能特性

- **Multi-Label Codebook Tagging / 多标签编码**: Applies bilingual keyword and regex rules with untagged coverage telemetry.
- **Theme Co-Occurrence Matrix / 主题共现矩阵**: Counts pairwise theme overlaps and highlights strongest co-occurring pairs.
- **Saturation Check / 饱和度检测**: Tracks cumulative unique codes across ordered response windows to flag thematic saturation.
- **Inter-Coder Kappa / 编码信度系数**: Calculates percent agreement, Cohen's kappa, and disagreement records across two coders.
- **Summary Reports / 报告渲染**: Generates Markdown tables or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `tag_responses` | Apply codebook rules to open-ended responses / 按编码本对文本多标签打标 |
| `compute_cooccurrence_matrix` | Compute pairwise theme co-occurrence counts / 计算主题共现矩阵 |
| `check_thematic_saturation` | Evaluate new-theme discovery curve across windows / 检测理论饱和度曲线 |
| `compute_intercoder_kappa` | Calculate Cohen's kappa and disagreements / 计算双编码员 Kappa 信度 |
| `render_codebook_report` | Output Markdown or JSON qualitative coding report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.survey_open_coder --list-tools
python -m src.survey_open_coder --tool tag_responses --args '{"responses":["Export is slow and pricing feels high"],"codebook":{"perf":["slow"],"pricing":["pricing"]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "compute_intercoder_kappa",
    {"coder_one": ["perf", "ui", "price"], "coder_two": ["perf", "ui", "docs"]},
)
print(out["result"]["kappa"], out["result"]["interpretation"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
