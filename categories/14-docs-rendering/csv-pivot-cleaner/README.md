# CSV Pivot Cleaner (`csv-pivot-cleaner`)

Pure-Python 3.12 stdlib plugin for profiling, cleaning, and pivoting CSV/TSV datasets with CSV, Markdown, or JSON output.

## Features / 核心功能

- **`profile_table`**: Detects delimiter automatically (comma or tab), infers column types (`int`, `float`, `bool`, `date`, `string`), and reports missing counts, unique values, and numeric summary stats.
- **`clean_table`**: Applies whitespace trimming, deduplication (all columns or key subset), missing-value imputation (literal or `mean`/`median`/`mode`), explicit type coercion, and date normalization to ISO `YYYY-MM-DD`.
- **`pivot_table`**: Builds pivot aggregations (`sum`, `count`, `avg`, `min`, `max`) by row index and optional pivot column, outputting CSV, Markdown table, or JSON records.

## Usage / 使用方式

```bash
python src/csv_pivot_cleaner.py --list-tools
python src/csv_pivot_cleaner.py --tool profile_table --args '{"data":"name,amount\nA,10\nB,20"}'
```

## Links / 相关链接

- Homepage: https://superai.fan
- Repository: https://github.com/superai-fan

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
