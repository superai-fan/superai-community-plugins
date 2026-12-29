# Self-Reflect Loop (`superai-self-reflect-loop`)

Pure-Python 3.12 standard-library iterative draft-critique-revise engine for agentic quality refinement.

- **Homepage**: https://superai.fan
- **Repository**: https://github.com/superai-fan
- **License**: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)

## Features (English)

- Executes draft -> critique -> revise loops from supplied revisions or Python callbacks (`run_callback_loop`).
- Enforces weighted rubric gates (required/forbidden terms, word bounds, headings, list structure, JSON validity).
- Tracks unified line diffs, Jaccard token similarity, score deltas, plateau detection, and `max_steps` budget guards.

## 功能特点（中文）

- 支持预置修订序列或回调驱动（`run_callback_loop`）的草稿-批判-修订迭代闭环。
- 提供加权量规闸门（必选/禁用词、词数区间、标题、列表结构及 JSON 合法性校验）。
- 自动追踪统一差异 diff、Jaccard 相似度、得分增量、平台期收敛检测及 `max_steps` 预算上限保护。

## Tools

| Tool | Description |
| --- | --- |
| `run_reflection_loop` | Run the draft-critique-revise loop with rubric gates, diff tracking, plateau detection, and step budget guard. |
| `evaluate_rubric_gate` | Check a single draft against weighted rubric criteria and return pass/fail feedback. |
| `compute_revision_diff` | Compute unified diff, line deltas, and token similarity between two revisions. |

## CLI Usage

```bash
python src/self_reflect_loop.py --list-tools
python src/self_reflect_loop.py --tool evaluate_rubric_gate --args '{"text": "Draft content", "rubric": {"min_words": 2}}'
```
