# Table Schema Documenter (`table-schema-doc`)

Pure-Python 3.12 stdlib plugin for parsing JSON Schema objects and SQL DDL (`CREATE TABLE`) definitions into Markdown data dictionaries, Mermaid `erDiagram` diagrams, and sample-row validation reports.

## Features / 核心功能

- **`generate_data_dictionary`**: Converts SQL DDL or JSON Schema into structured table metadata and clean Markdown data dictionary tables (column, type, nullable, PK/FK/Unique, default, description).
- **`generate_mermaid_er`**: Emits Mermaid `erDiagram` markup including entity fields (`PK`, `FK`, `UK`) and inferred foreign-key or `$ref` relationships.
- **`validate_sample_rows`**: Validates sample row dictionaries against parsed SQL DDL or JSON Schema rules (required/NOT NULL, types, enum, numeric min/max, string maxLength, primary key uniqueness).

## Usage / 使用方式

```bash
python src/table_schema_doc.py --list-tools
python src/table_schema_doc.py --tool generate_data_dictionary --args '{"source_type":"sql","schema":"CREATE TABLE users (id INT PRIMARY KEY, email VARCHAR(120) NOT NULL UNIQUE);"}'
```

## Links / 相关链接

- Homepage: https://superai.fan
- Repository: https://github.com/superai-fan

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
