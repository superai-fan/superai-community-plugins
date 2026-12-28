# mobile-deep-test

**Cross-OS Route-Pattern Matcher & Fuzzer / 移动端路由正则匹配与边界测试器**

Pure Python 3.12 stdlib plugin that generates deterministic edge-case URL fuzz suites for declarative mobile app route patterns, validates route precedence and multi-match ambiguity, tests trailing-slash/encoding/double-slash robustness, and checks parameter extraction constraints.

纯 Python 3.12 标准库插件：为声明式移动端路由规则生成确定性边界测试 URL 套件，检测多规则匹配歧义与优先级倒挂，验证尾斜杠/双重斜杠/非法编码鲁棒性以及参数约束。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_edge_urls` | Produce a deterministic edge-case URL matrix (trailing slash, double slash, encoded chars, long IDs, traversal). / 生成确定性边界测试 URL 集合（尾斜杠、双斜杠、编码字符、超长 ID 等）。 |
| `run_route_test_suite` | Execute assertion-based route match tests checking expected screen and extracted parameters. / 执行断言式路由匹配测试并验证命中视图与提取参数。 |
| `find_ambiguous_matches` | Probe a route table with edge URLs to flag inputs matching multiple competing route patterns. / 用边界 URL 探测路由表，标记同时命中多条竞争规则的歧义输入。 |
| `validate_param_constraints` | Check captured route parameters against type/regex constraints (`int`, `uuid`, `slug`, `enum`). / 对提取的路由参数执行 `int`/`uuid`/`slug`/`enum` 约束校验。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_deep_test --list-tools

python -m src.mobile_deep_test --tool generate_edge_urls --args '{"pattern":"/orders/:id","base_origin":"https://app.example.com"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
