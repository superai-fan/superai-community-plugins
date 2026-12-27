# Context Needle Benchmark QA / 大海捞针上下文评测器

Offline synthetic Needle-in-a-Haystack (NIAH) benchmark generator and QA tool built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线大海捞针（NIAH）长上下文基准生成与质量审计插件，零网络依赖。

## Features / 核心功能

- Build deterministic single-needle or multi-needle haystack documents placed at exact depth percentages.
- Plan balanced `(context_length, depth_pct)` evaluation grids covering start, middle ("lost-in-the-middle"), and end positions.
- Detect accidental keyword or value collisions between inserted needles and background filler text.
- Score model responses for exact/partial multi-needle recall and summarize lost-in-the-middle degradation.

- 构建确定性的单针或多针长文本测试样本，精准控制植入深度百分比。
- 规划覆盖开头、中间与结尾的均衡 `(context_length, depth_pct)` 评测矩阵。
- 检测植入信息与背景填充文本之间是否存在意外的关键词或答案值碰撞。
- 评估模型回答的多针精确/部分召回率并定位中段退化盲区。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_haystack_case` | Assemble a synthetic haystack containing one or more needles at target depths. | 生成在指定深度植入一条或多条关键信息的合成样本。 |
| `plan_depth_grid` | Generate a balanced length-by-depth NIAH evaluation matrix. | 生成均衡的上下文长度与深度二维评测矩阵。 |
| `check_keyword_collisions` | Audit haystack text for accidental leaks or distractor overlaps with needle facts. | 检测背景文本与目标信息之间的意外关键词/值碰撞。 |
| `score_needle_recall` | Grade responses against expected needle keys and summarize depth-bucket accuracy. | 按期望事实关键词评分并汇总各深度分桶召回率。 |

## CLI Usage / 命令行用法

```bash
python -m src.context_needle_qa --list-tools
python -m src.context_needle_qa --tool plan_depth_grid --args '{"context_lengths": [4000, 16000], "depths": [0.1, 0.5, 0.9]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

case = handle_tool(
    "build_haystack_case",
    {
        "target_words": 180,
        "needles": [{"id": "n1", "text": "The launch code is cobalt-42.", "depth_pct": 0.5, "keywords": ["cobalt-42"]}],
    },
)
assert case["ok"] is True
print(case["result"]["placements"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
