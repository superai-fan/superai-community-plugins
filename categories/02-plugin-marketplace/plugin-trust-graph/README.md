# Plugin Trust Graph / 插件信任图谱分析器

Publisher-verifier-dependency web-of-trust graph analyzer. Pure Python 3.12 standard library, zero network calls.

面向发布者、验证者与插件依赖关系的信任图谱分析器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Propagate transitive trust scores from root verifiers across weighted attestation and dependency edges with cycle-safe decay.
- Detect plugins and chains lacking any valid path to a trusted root verifier.
- Compute downstream compromise blast radius for any compromised publisher, verifier, or plugin dependency.
- Rank critical trust bottlenecks whose removal causes the largest loss in verified coverage.
- Render structured Markdown web-of-trust audit reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `propagate_trust_scores` | Propagate decayed transitive trust scores from trusted roots. | 从可信根节点传递并衰减计算全图信任评分。 |
| `detect_unverified_paths` | Find nodes lacking any path from a trusted root verifier. | 检测缺乏可信根验证路径的节点与插件。 |
| `compute_blast_radius` | Compute transitive downstream impact of a compromised node. | 计算指定节点失陷后的传递影响爆炸半径。 |
| `rank_trust_bottlenecks` | Identify single-point-of-failure nodes by coverage drop. | 按信任覆盖损失识别单点瓶颈节点。 |
| `render_trust_report` | Render a Markdown web-of-trust posture and bottleneck report. | 输出 Markdown 格式的信任图谱态势与瓶颈报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_trust_graph --list-tools
python -m src.plugin_trust_graph --tool compute_blast_radius --args '{"compromised": "dep-core", "nodes": ["dep-core", "plug-a"], "edges": [{"source": "dep-core", "target": "plug-a", "weight": 0.9, "kind": "dependency"}]}'
```

## Python API / Python 调用示例

```python
from src.plugin_trust_graph import handle_tool

res = handle_tool(
    "propagate_trust_scores",
    {
        "roots": ["root-ca"],
        "edges": [
            {"source": "root-ca", "target": "verifier-1", "weight": 0.95, "kind": "attestation"},
            {"source": "verifier-1", "target": "plugin-alpha", "weight": 0.9, "kind": "attestation"},
        ],
    },
)
print(res["ok"], res["result"]["scores"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
