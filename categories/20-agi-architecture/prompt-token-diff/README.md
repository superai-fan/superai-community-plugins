# Prompt Edit Token-Delta & Cache-Break QA / 提示词修改 Token 增量与缓存失效审计器

`superai-prompt-token-diff` is a pure-stdlib MCP plugin for locating exact prefix-cache invalidation offsets between prompt revisions, measuring token deltas, and modeling cache-break cost impact.

本插件为纯 Python 3.12 标准库实现的提示词修改增量与缓存失效审计器，精确定位前缀缓存失效偏移点、量化 Token 增量并评估缓存重算成本。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `diff_prompt_cache` | Finds exact char/token offset where two prompt versions diverge, computing retained prefix vs invalidated suffix ratios. | 找出两个提示词版本的精确分叉字符/Token 偏移，计算保留前缀与失效后缀占比。 |
| `estimate_invalidation_cost` | Models one-time and steady-state USD token delta caused by a prompt edit at a given call volume. | 估算提示词改动在指定调用量下引起的一次性缓存击穿与稳态成本变化。 |
| `audit_edit_safety` | Grades a prompt edit as `cache_friendly`, `partial_invalidation`, or `full_cache_bust` with remediation advice. | 将提示词修改评级为缓存友好、部分失效或全量击穿并提供移动建议。 |
| `suggest_tail_relocation` | Detects added lines placed near the start of a prompt and shows how moving them to the suffix preserves cache hits. | 识别插入在提示词头部的改动行，模拟移至尾部后的缓存保留收益。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_token_diff --list-tools
python -m src.prompt_token_diff --tool diff_prompt_cache --args '{"prompt_v1":"Rule A. Rule B.","prompt_v2":"Rule A. Rule C."}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
