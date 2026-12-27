# ERD Diagram Forge / 实体关系图与 Schema 分析工坊

Pure-Python 3.12 stdlib ERD schema analyzer, Mermaid `erDiagram` generator, and accessible SVG renderer with zero external dependencies and zero network calls.
纯 Python 3.12 标准库实体关系图（ERD）分析与渲染插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/diagram-erd-forge>
- License: MIT

## Features / 核心功能

- **DDL & Spec Parsing**: Parses concise JSON table specs or SQL `CREATE TABLE` DDL including `PRIMARY KEY`, `FOREIGN KEY ... REFERENCES`, `UNIQUE`, and `NOT NULL`.
  **DDL 与规范解析**：支持 JSON 表结构或 SQL `CREATE TABLE` DDL 解析，自动提取主外键与约束。
- **Integrity Validation**: Flags missing primary keys, dangling foreign-key targets, type mismatches, duplicate names, and orphan tables.
  **完整性校验**：检测缺失主键、悬空外键、字段类型不匹配、重复定义与孤立表。
- **Auto-Layout & Accessible SVG**: Computes clean grid coordinates and emits `light`/`dark` SVG diagrams with ARIA labels, `<title>` tooltips, and safe XML escaping.
  **自动布局与无障碍 SVG**：计算网格节点坐标并输出支持明暗主题、ARIA 属性与安全转义的 SVG。
- **Mermaid Export**: Generates standard `erDiagram` syntax with inferred cardinality (`||--o{`, `||--|{`, `||--||`).
  **Mermaid 导出**：生成标准 `erDiagram` 文本并标注基数关系。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_ddl` | Parse SQL `CREATE TABLE` DDL into a structured ERD schema. |
| `validate_schema` | Audit referential integrity, PK coverage, FK type matches, and orphan tables. |
| `compute_layout` | Compute grid coordinates, node dimensions, and edge anchors. |
| `render_mermaid_erd` | Render valid Mermaid `erDiagram` syntax from schema or DDL. |
| `render_svg_erd` | Render accessible dark/light SVG entity-relationship diagram. |

## CLI Usage / 命令行用法

```bash
python -m src.diagram_erd_forge --list-tools
python -m src.diagram_erd_forge --tool render_mermaid_erd --args '{"ddl":"CREATE TABLE users (id INT PRIMARY KEY); CREATE TABLE posts (id INT PRIMARY KEY, user_id INT REFERENCES users(id));"}'
```

## Python API Example / Python 调用示例

```python
from src.diagram_erd_forge import handle_tool

out = handle_tool("validate_schema", {
    "ddl": "CREATE TABLE users (id INT PRIMARY KEY); CREATE TABLE orders (id INT PRIMARY KEY, user_id INT REFERENCES users(id));"
})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
