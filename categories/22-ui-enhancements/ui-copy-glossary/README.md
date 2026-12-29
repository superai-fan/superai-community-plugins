# Product UI Terminology & Button-Verb QA (`superai-ui-copy-glossary`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing product UI label dictionaries against canonical EN/ZH terminology glossaries, enforcing button-verb and punctuation consistency, and generating Markdown styleguides.

### Tools

- `audit_ui_terminology`: Scan UI strings against preferred vs forbidden synonym glossary rules and report replacement suggestions.
- `audit_button_verbs`: Audit button labels for trailing periods, vague verbs, duplicate labels, and verb-led phrasing.
- `check_bilingual_consistency`: Detect fullwidth/halfwidth punctuation mixing between EN and ZH string maps and verify key parity.
- `build_glossary_report_md`: Export a structured bilingual Markdown terminology styleguide.

### CLI Usage

```bash
python -m src.ui_copy_glossary --list-tools
python -m src.ui_copy_glossary --tool audit_ui_terminology --args '{"strings":{"btn":"Log in to proceed","zh_btn":"请立即登陆"}}'
python -m src.ui_copy_glossary --tool audit_button_verbs --args '{"buttons":["Save.","Delete project","OK"]}'
python -m src.ui_copy_glossary --tool check_bilingual_consistency --args '{"en":{"msg":"Hello world"},"zh":{"msg":"你好,世界"}}'
python -m src.ui_copy_glossary --tool build_glossary_report_md --args '{"title":"Product UI Glossary"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的产品界面术语与按钮动词一致性审计器，零外部依赖、零网络请求。

### 工具列表

- `audit_ui_terminology`：对照标准术语表扫描界面文案中的禁用同义词与错别字（如 `Log in` vs `Sign in`、`登陆` vs `登录`）。
- `audit_button_verbs`：检查按钮末尾句号、模糊动作词与重复文案。
- `check_bilingual_consistency`：检测中英文文案中的全角/半角标点混用及键对齐问题。
- `build_glossary_report_md`：导出结构化的中英双语 Markdown 术语规范文档。

### 命令行用法

```bash
python -m src.ui_copy_glossary --list-tools
python -m src.ui_copy_glossary --tool audit_ui_terminology --args '{"strings":{"login":"Log in","zh_login":"登陆"}}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
