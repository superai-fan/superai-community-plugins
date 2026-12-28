# Prompt Prefix/Suffix Cache Layout Optimizer / 提示词静态前缀与动态后缀缓存拆分器

`superai-prompt-cache-split` is a pure-stdlib MCP plugin for separating invariant prompt prefixes from volatile suffixes, auditing cache breakers (timestamps/UUIDs), and projecting prefix-cache savings.

本插件为纯 Python 3.12 标准库实现的提示词缓存结构优化器，支持动静区块重排、前缀缓存破坏因子审计（时间戳/随机 ID 置顶）、跨调用最长公共前缀测量及省费测算。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `optimize_layout` | Reorders prompt sections placing static rules, schemas, and few-shot blocks first and volatile variables last with cache-breakpoint hints. | 重排提示词模块，将静态规则、Schema 与少样本置于前缀，动态变量移至后缀并给出缓存断点。 |
| `detect_cache_breakers` | Scans prompt prefix text for timestamps, UUIDs, counters, and early placeholder variables that invalidate prefix caching. | 扫描前缀中的时间戳、UUID、随机号与前置动态占位符等缓存破坏因子。 |
| `measure_common_prefix` | Computes token-level longest common prefix (LCP) across a batch of rendered prompts to measure real cacheable ratio. | 计算一批渲染后提示词的 Token 级最长公共前缀（LCP），衡量实际可缓存占比。 |
| `estimate_cache_savings` | Estimates total token cost before and after prefix caching given hit rate, cache write surcharge, and read discount. | 结合缓存命中率、写入溢价与读取折扣估算启用前缀缓存后的净省费。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_cache_split --list-tools
python -m src.prompt_cache_split --tool measure_common_prefix --args '{"prompts":["System rule A. User 1","System rule A. User 2"]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
