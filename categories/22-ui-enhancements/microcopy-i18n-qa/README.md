# UI i18n Key Parity & Expansion QA Auditor (`superai-microcopy-i18n-qa`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing UI localization JSON bundles for key parity, placeholder/markup consistency, CLDR pluralization coverage, and visual layout expansion risk.

### Tools

- `diff_locale_keys`: Flatten nested locale JSON dictionaries and compare base vs target locales for missing keys, orphan keys, empty strings, untranslated copies, and coverage percentages.
- `check_placeholder_parity`: Detect mismatched `{var}`, `{{var}}`, printf (`%s`, `%d`), and inline XML/HTML tag tokens between base and translated strings.
- `audit_expansion_risk`: Measure observed and projected visual width expansion (with CJK double-width accounting) across `en`, `zh`, `de`, `ja`, `fr`, `es`, and flag likely truncation on compact UI labels.
- `check_plural_coverage`: Verify pluralized key groups against target locale CLDR plural categories (`one`/`other`, `other`, `one`/`few`/`many`/`other`, etc.).

### CLI Usage

```bash
python -m src.microcopy_i18n_qa --list-tools
python -m src.microcopy_i18n_qa --tool diff_locale_keys --args '{"base":{"nav":{"home":"Home","about":"About"}},"targets":{"zh":{"nav":{"home":"首页"}}}}'
python -m src.microcopy_i18n_qa --tool check_placeholder_parity --args '{"base":{"greet":"Hello {name}"},"target":{"greet":"你好"}}'
python -m src.microcopy_i18n_qa --tool audit_expansion_risk --args '{"base":{"btn":"Save"},"targets":{"de":{"btn":"Einstellungen speichern"}}}'
python -m src.microcopy_i18n_qa --tool check_plural_coverage --args '{"locale":"ru","bundle":{"items":{"one":"1 item","other":"{n} items"}}}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的界面多语言文案键对齐与膨胀率审计器，零外部依赖、零网络请求。

### 工具列表

- `diff_locale_keys`：展平嵌套多语言 JSON 资源，对比缺失键、孤儿键、空值、疑似未翻译副本与覆盖率。
- `check_placeholder_parity`：校验 `{var}`、`{{var}}`、`%s`/`%d` 占位符及内联标签在译文中的一致性。
- `audit_expansion_risk`：综合实际与预估视觉宽度膨胀率（兼容 CJK 双倍宽度），识别按钮与标签的截断风险。
- `check_plural_coverage`：根据目标语言的 CLDR 复数规则检查复数键分组是否完整。

### 命令行用法

```bash
python -m src.microcopy_i18n_qa --list-tools
python -m src.microcopy_i18n_qa --tool diff_locale_keys --args '{"base":{"a":"Hi","b":"Bye"},"targets":{"zh":{"a":"你好"}}}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
