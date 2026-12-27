# Fact Conflict Merge / 记忆事实冲突消解器

Pure-Python 3.12 stdlib memory fact contradiction detector and reconciler for subject-predicate-object (SPO) triples.
纯 Python 3.12 标准库离线记忆事实冲突检测与消解插件，面向 SPO 三元组知识记忆治理。

- Homepage: <https://superai.fan/plugins/fact-conflict-merge>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Triple Normalization**: Canonicalizes subject, predicate, and object strings using whitespace cleanup, alias dictionaries, timestamp parsing, and confidence clamping.
  **三元组归一化**：支持主语/谓词别名映射、空白与大小写规范化、ISO 时间解析及置信度裁剪。
- **Four Conflict Classes**: Detects duplicate aliases, direct value conflicts, temporal supersession, and mutually exclusive predicate pairs (including negation flips).
  **四类冲突检测**：识别别名重复、直接值冲突、时间覆盖与互斥谓词（含否定极性冲突）。
- **Configurable Merge Strategies**: Supports `latest_wins`, `highest_confidence`, `source_priority`, and `flag_for_review`.
  **可配置合并策略**：支持最新优先、最高置信度、来源优先级与人工复核标记。
- **Audit Trail & Diffing**: Outputs canonical facts, review queues, structured audit trails, fact-set diffs, and resolution summaries.
  **审计与差异对比**：输出规范化事实、复核队列、完整审计链、新旧事实集差异与汇总统计。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `normalize_facts` | Normalize raw SPO triples with optional alias maps and validation warnings. |
| `detect_conflicts` | Classify duplicate aliases, direct conflicts, temporal supersessions, and exclusive predicates. |
| `merge_facts` | Reconcile facts using a chosen strategy and return canonical facts plus audit trail. |
| `diff_fact_sets` | Compare baseline and incoming fact sets (added, unchanged, superseded, conflicting). |
| `summarize_audit` | Aggregate conflict counts, resolution actions, source win rates, and unresolved items. |

## CLI Usage / 命令行用法

```bash
python -m src.fact_conflict_merge --list-tools
python -m src.fact_conflict_merge --tool detect_conflicts --args '{"facts": [{"subject": "Alice", "predicate": "lives_in", "object": "Tokyo"}, {"subject": "alice", "predicate": "lives_in", "object": "Osaka"}]}'
```

## Python API Example / Python 调用示例

```python
from src.fact_conflict_merge import handle_tool

facts = [
    {"id": "f1", "subject": "Alice", "predicate": "timezone", "object": "UTC", "timestamp": "2026-01-01T00:00:00Z"},
    {"id": "f2", "subject": "Alice", "predicate": "timezone", "object": "UTC+8", "timestamp": "2026-06-01T00:00:00Z"},
]
out = handle_tool("merge_facts", {"facts": facts, "strategy": "latest_wins"})
print(out["ok"], out["result"]["canonical_facts"][0]["object"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
