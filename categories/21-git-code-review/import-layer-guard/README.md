# Clean-Architecture Layer Import Boundary Guard (`import-layer-guard`)

分层架构导入边界静态守卫 — Pure Python stdlib MCP plugin using `ast.parse` only to enforce clean-architecture layer import rules (e.g. `domain` must not import `infra` or `api`), report violation matrices, and generate Mermaid layer-dependency diagrams highlighting boundary leaks.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_layer_boundaries` | Audit Python modules against declared `layer -> allowed_deps` or `forbidden_deps` policies. | 按声明的层间允许/禁止规则审计 Python 模块导入边界。 |
| `build_layer_matrix` | Summarize observed import counts between architectural layers as an NxN matrix. | 统计各架构层之间的实际导入次数并输出 NxN 依赖矩阵。 |
| `suggest_layer_mapping` | Infer candidate layer assignments from file paths (`domain`, `app`, `api`, `infra`, `shared`). | 根据文件路径前缀自动推断模块所属架构层建议。 |
| `render_layer_mermaid` | Render a Mermaid `flowchart LR` highlighting illegal cross-layer imports. | 生成高亮非法越界导入边的 Mermaid `flowchart LR` 架构图。 |

## CLI Usage / 命令行用法

```bash
python -m src.import_layer_guard --list-tools
python -m src.import_layer_guard --tool check_layer_boundaries --args '{"modules":{"domain/order.py":"from infra import db\n","infra/db.py":"X=1\n"}}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `typing`).
- Strictly parses text via `ast.parse`; zero dynamic imports, execution, or network access.
