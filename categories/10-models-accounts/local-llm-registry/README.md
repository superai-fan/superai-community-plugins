# Local LLM Registry / 本地大模型目录与显存估算器

**ID:** `superai-local-llm-registry`  
**Category:** 模型与账号接入  
**Execution Mode:** `local_bridge`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Local LLM Registry manages local model metadata specs (Ollama, GGUF, llama-style), estimates VRAM footprints across quantization levels (Q4/Q8/FP16 and more) including KV cache, matches models to hardware and capability constraints, and merges discovery manifests from multiple sources.

本地大模型目录与显存估算器用于管理 Ollama/GGUF/llama 风格的本地模型元数据，按 Q4/Q8/FP16 等量化精度与 KV Cache 估算显存占用，按硬件与能力筛选模型，并合并多源发现清单。

## Features / 核心特性

- **VRAM estimator / 显存估算**: Calculates weight memory, KV cache footprint, runtime overhead, recommended GPU tier, and fit status across Q2–FP32 quantization profiles.
- **Capability matcher / 能力匹配**: Filters and ranks candidate models by required capabilities (`chat`, `code`, `vision`, `tools`, `reasoning`, `embedding`), minimum context length, format, and available VRAM.
- **Manifest merger / 清单合并**: Deduplicates multiple Ollama/GGUF/llama manifests, tracks provenance sources, and resolves conflicts cleanly.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `estimate_vram` | Estimate total VRAM footprint (weights + KV cache + overhead) for a model spec. |
| `match_models` | Filter and rank local catalog models against capability, context, format, and VRAM constraints. |
| `merge_manifests` | Merge and deduplicate multiple local model discovery manifests with source tracking. |

## CLI Usage / 命令行用法

```text
python src/local_llm_registry.py --list-tools
python src/local_llm_registry.py --tool estimate_vram --args '{"params_b":8,"quantization":"Q4_K_M","context_length":8192,"available_vram_gb":12}'
```

## Python API Example / Python 调用示例

```python
from src.local_llm_registry import handle_tool

est = handle_tool(
    "estimate_vram",
    {"params_b": 7.0, "quantization": "Q4_K_M", "context_length": 4096, "available_vram_gb": 8},
)
assert est["ok"] is True and est["result"]["fits_vram"] is True
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
