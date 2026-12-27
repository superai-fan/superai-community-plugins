# CSV Dialect & Schema Inferer / CSV 方言探测与模式推断器

Pure-Python 3.12 stdlib CSV/TSV dialect sniffer, semantic column-type profiler, dirty-row auditor, JSON Schema emitter, and SQL DDL generator.
纯 Python 3.12 标准库 CSV/TSV 方言探测、语义类型推断、脏行质量审查以及 JSON Schema / SQL DDL 自动生成插件，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Dialect Sniffing**: Detects delimiter (`,`, `\t`, `;`, `|`), quote character, line endings (`CRLF`/`LF`), header presence, and ragged row consistency.
  **方言探测**：自动识别分隔符、引号符、换行符、表头与列宽一致性。
- **Semantic Type Inference**: Classifies columns as `integer`, `float`, `boolean`, `date`, `iso_datetime`, `email`, `uuid`, `enum`, or `string` with nullability, cardinality, skewness, and Tukey outlier counts.
  **语义类型推断**：精确识别常见业务与时间类型，并统计基数、空值率、偏度与异常值。
- **Dirty-Row Detection**: Flags ragged rows, duplicate records, and minority type mismatches with exact line numbers and cell snippets.
  **脏行检测**：定位列宽异常行、重复记录与类型冲突单元格。
- **Schema & DDL Codegen**: Emits JSON Schema Draft 2020-12 and dialect-specific `CREATE TABLE` DDL (`postgres`, `mysql`, `sqlite`).
  **Schema 与建表语句生成**：一键输出 JSON Schema 与多方言 SQL DDL。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `sniff_dialect` | Detect delimiter, quoting, line ending, header row, and consistency stats. |
| `infer_schema` | Infer semantic column types, null/cardinality/skew/outlier stats, and candidate PKs. |
| `find_dirty_rows` | Identify ragged rows, duplicates, and cell-level type mismatches. |
| `emit_json_schema` | Generate a JSON Schema Draft 2020-12 document from inferred CSV columns. |
| `emit_sql_ddl` | Generate `CREATE TABLE` DDL for `postgres`, `mysql`, or `sqlite`. |

## CLI Usage / 命令行用法

```bash
python -m src.csv_schema_infer --list-tools
python -m src.csv_schema_infer --tool emit_sql_ddl --args '{"csv_text": "id,email,active\n1,a@example.com,true\n2,b@example.com,false\n", "table_name": "users", "dialect": "postgres"}'
```

## Python API Example / Python 调用示例

```python
from src.csv_schema_infer import handle_tool

out = handle_tool("infer_schema", {"csv_text": "id,status\n1,open\n2,closed\n"})
print(out["ok"], out["result"]["columns"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
