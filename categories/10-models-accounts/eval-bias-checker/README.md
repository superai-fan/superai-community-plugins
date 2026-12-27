# Eval Bias Checker / 评测偏差审计器

Offline LLM evaluation suite bias auditor built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 LLM 评测偏差审计插件，零网络依赖。

## Features / 核心功能

- Measure position-swap consistency, flip rate, and first-slot vs second-slot preference skew in pairwise judging.
- Quantify verbosity/length bias via Pearson correlation between length deltas and score/win outcomes.
- Detect self-preference bias when a judge evaluates its own family outputs versus external models.
- Audit refusal-rate skew across cohorts and compute Expected Calibration Error (ECE-lite) in one combined suite.

- 量化成对裁判在位置交换测试中的一致率、翻转率与首/尾位置偏好倾斜。
- 通过长度差与得分/胜率之间的皮尔逊相关系数度量长度/啰嗦偏好。
- 对比同源与异源模型得分，识别 LLM 裁判的自偏好偏差。
- 在综合审计中同时检查不同分组的拒答率倾斜与期望校准误差（ECE-lite）。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_position_bias` | Compute swap flip rate, consistency, and slot skew from forward/reversed pairs. | 从正反序成对判分中计算翻转率、一致率与位置倾斜。 |
| `check_length_bias` | Measure verbosity bias correlation and longer-output win rate. | 计算输出长度差与判分结果的相关性及长文胜率。 |
| `check_self_preference` | Compare judge win/score rates on own-model vs peer-model candidates. | 对比裁判对同源模型与外部模型的偏好差值。 |
| `audit_eval_bias_suite` | Run position, length, self-preference, refusal skew, and calibration gap checks. | 一键汇总位置、长度、自偏好、拒答倾斜与校准误差审计。 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_bias_checker --list-tools
python -m src.eval_bias_checker --tool check_position_bias --args '{"pairs": [{"forward": "first", "reversed": "first"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "check_position_bias",
    {"pairs": [{"forward": "first", "reversed": "first"}, {"forward": "first", "reversed": "second"}]},
)
assert res["ok"] is True
print(res["result"]["flip_rate"], res["result"]["flagged"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
