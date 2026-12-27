# BibTeX Citation Formatter (`bib-citation-fmt`)

Pure-Python 3.12 stdlib plugin for parsing BibTeX bibliographies, formatting references into APA, MLA, IEEE, Chicago, and GB/T 7714-2015 citation styles, and linting for duplicate DOIs/titles or missing fields.

## Features / 核心功能

- **`parse_bibtex`**: Parses `@article`, `@book`, `@inproceedings`, `@misc`, and `@string` macros with nested-brace handling and author name parsing.
- **`format_citations`**: Outputs formatted citations in `apa`, `mla`, `ieee`, `chicago`, or `gbt7714` styles with optional sorting by key, author, or year.
- **`lint_bibliography`**: Detects duplicate citation keys, duplicate DOIs (normalized), duplicate normalized titles, and missing required/recommended fields.

## Usage / 使用方式

```bash
python src/bib_citation_fmt.py --list-tools
python src/bib_citation_fmt.py --tool format_citations --args '{"bibtex":"@article{k1,author={Doe, Jane},title={Demo},journal={J. Test},year={2025}}","style":"apa"}'
```

## Links / 相关链接

- Homepage: https://superai.fan
- Repository: https://github.com/superai-fan

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
