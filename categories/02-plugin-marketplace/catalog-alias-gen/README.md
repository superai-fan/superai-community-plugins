# Catalog Alias Generator / 插件别名重定向校验器

Marketplace synonym, fuzzy-redirect, and legacy-slug-alias table builder and validator. Pure Python 3.12 standard library, zero network calls.

插件市场同义词、模糊重定向与旧标识别名表构建与校验器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Build normalized legacy-slug alias tables from explicit renames and fuzzy matching against canonical slugs.
- Validate alias maps to catch redirect loops, self-redirects, multi-hop chains, and dead targets.
- Resolve incoming slugs via canonical lookup, alias chains, or fuzzy fallback with confidence scores.
- Flatten multi-hop redirect chains into single-hop mappings while isolating cyclic aliases.
- Render structured Markdown alias-health reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_alias_table` | Map legacy slugs to canonical catalog slugs with confidence. | 将旧标识映射为规范目录标识并附置信度。 |
| `validate_alias_table` | Detect loops, self-redirects, chains, and dead targets. | 检测环路、自指向、多跳链路与死链目标。 |
| `resolve_slug_alias` | Resolve a slug via exact, alias chain, or fuzzy match. | 通过精确、别名链或模糊匹配解析标识。 |
| `flatten_redirect_chains` | Collapse multi-hop redirect chains into single hops. | 将多跳重定向链扁平化为单跳映射。 |
| `render_alias_report` | Render a Markdown alias validation and flattening report. | 输出 Markdown 格式的别名校验与扁平化报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_alias_gen --list-tools
python -m src.catalog_alias_gen --tool validate_alias_table --args '{"canonical_slugs": ["new-a"], "aliases": {"old-a": "new-a"}}'
```

## Python API / Python 调用示例

```python
from src.catalog_alias_gen import handle_tool

res = handle_tool(
    "flatten_redirect_chains",
    {"aliases": {"v1-tool": "v2-tool", "v2-tool": "final-tool"}, "canonical_slugs": ["final-tool"]},
)
print(res["ok"], res["result"]["flattened"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
