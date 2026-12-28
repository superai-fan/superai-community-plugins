# Localized Input Mask & Validation Pattern Lab (`superai-input-mask-format`)

## English

Pure Python 3.12 standard-library MCP plugin for compiling declarative UI input masks (`9`=digit, `A`=letter, `*`=alphanumeric), formatting raw inputs, validating localized presets, and formatting multi-currency amounts with bilingual accessibility hints.

### Tools

- `compile_input_mask`: Convert a mask template into an anchored regex, HTML5 `pattern`, `inputmode`, placeholder, and bilingual EN/ZH help copy.
- `apply_input_mask`: Format raw user text against a mask template and report completion state and remaining slots.
- `validate_masked_value`: Validate input against a custom mask or built-in preset (`iso_date`, `us_date`, `us_zip`, `ca_postal`, `jp_postal`, `license_key`, `hex_color`).
- `format_currency_value`: Format numeric amounts with locale-appropriate symbols, thousands separators, and decimal precision (`USD`, `EUR`, `GBP`, `JPY`, `CNY`).

### CLI Usage

```bash
python -m src.input_mask_format --list-tools
python -m src.input_mask_format --tool compile_input_mask --args '{"mask":"AAAA-9999-****"}'
python -m src.input_mask_format --tool apply_input_mask --args '{"raw":"ab12cd34","mask":"AA-99-AA-99"}'
python -m src.input_mask_format --tool validate_masked_value --args '{"value":"2026-12-26","preset":"iso_date"}'
python -m src.input_mask_format --tool format_currency_value --args '{"amount":12345.6,"currency":"EUR"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的本地化输入掩码与格式校验模式工坊，零外部依赖、零网络请求。

### 工具列表

- `compile_input_mask`：将掩码模板（`9`=数字、`A`=字母、`*`=字母数字）编译为正则、HTML `pattern`、`inputmode`、占位符及双语无障碍提示。
- `apply_input_mask`：按掩码自动格式化原始输入并返回完成状态与剩余槽位数。
- `validate_masked_value`：校验自定义掩码或内置预设（日期、邮编、授权密钥、十六进制色值）。
- `format_currency_value`：按多币种规范格式化金额（千分位、小数位与符号位置）。

### 命令行用法

```bash
python -m src.input_mask_format --list-tools
python -m src.input_mask_format --tool format_currency_value --args '{"amount":8899.5,"currency":"CNY"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
