# Container Layer Manifest Differ / 容器镜像层差异与瘦身分析器

Pure-Python 3.12 stdlib offline container image layer-manifest differ, cache-bust pinpoint detector, and slimming advisor.
纯 Python 3.12 标准库离线容器镜像层清单差异分析、缓存失效定位与瘦身建议插件。

- Homepage: <https://superai.fan/plugins/docker-layer-diff>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Layer Manifest Diffing**: Compares v1 vs v2 image layer lists by digest, size, and `created_by` command to report total delta, shared prefix, invalidated tail, and added/removed layers.
  **镜像层精准对比**：按摘要、体积与构建指令计算总增量、共享前缀与失效尾部。
- **Cache-Bust Pinpointing**: Identifies the exact first layer index where digests diverge and quantifies how many megabytes must be re-pulled/re-pushed downstream.
  **缓存失效定位**：精确锁定首个分叉层并计算连带重新拉取的字节开销。
- **Bloat Hotspot Ranking**: Ranks largest layers by share of total image size and flags oversized `RUN` / package-cache / temp-build layers.
  **膨胀热点排序**：按体积占比排序并识别包管理器缓存与构建工具残留层。
- **Slimming Recommendations**: Emits actionable multi-stage, cache-cleanup, and layer-ordering advice with estimated byte savings.
  **瘦身优化建议**：针对性给出多阶段拆分、缓存清理与层重排建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_layers` | Compare v1 vs v2 layer manifests for size delta, shared prefix, and cache-bust index. |
| `find_bloat_hotspots` | Rank largest image layers and flag oversized package/build layers. |
| `recommend_slimming` | Emit prioritized slimming recommendations from a layer manifest. |
| `summarize_manifest` | Compute layer count, total MB, empty-layer count, and top-heavy ratio. |
| `check_size_budget` | Enforce total image MB and max growth delta budgets against CI thresholds. |

## CLI Usage / 命令行用法

```bash
python -m src.docker_layer_diff --list-tools
python -m src.docker_layer_diff --tool summarize_manifest --args '{"layers": [{"digest": "sha256:a", "size_bytes": 10485760, "command": "FROM base"}]}'
```

## Python API Example / Python 调用示例

```python
from src.docker_layer_diff import handle_tool

v1 = [{"digest": "sha256:1", "size_bytes": 50000000, "command": "base"}]
v2 = [{"digest": "sha256:1", "size_bytes": 50000000, "command": "base"}, {"digest": "sha256:2", "size_bytes": 10000000, "command": "app"}]
out = handle_tool("diff_layers", {"v1": v1, "v2": v2})
print(out["ok"], out["result"]["size_delta_bytes"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
