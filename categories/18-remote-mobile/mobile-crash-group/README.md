# mobile-crash-group

**Mobile Stacktrace Normalizer & Crash Grouper / 移动端崩溃堆栈归一化与聚类器**

Pure Python 3.12 stdlib plugin that normalizes iOS/Swift, Android/Java/Kotlin, and JavaScript/React-Native crash stacktraces (stripping hex offsets, build hashes, thread IDs, and line/column jitter), computes deterministic SHA-256 crash fingerprints over app-owned frames, clusters duplicate events, and outputs prioritized triage digests.

纯 Python 3.12 标准库插件：归一化 iOS/Android/JS 崩溃堆栈（剔除内存偏移、构建哈希、线程编号及行列抖动），基于业务帧生成确定性 SHA-256 崩溃指纹，聚合同源崩溃并生成按影响排序的分诊报告。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `normalize_stacktrace` | Strip hex addresses, line/column numbers, UUIDs, and detect system vs app frames. / 剔除内存地址、行列号与 UUID，并区分系统帧与业务帧。 |
| `fingerprint_crash` | Compute a deterministic crash signature hash from exception type and top-N normalized app frames. / 根据异常类型与前 N 条业务帧计算稳定崩溃指纹哈希。 |
| `group_crash_events` | Cluster raw crash events by fingerprint, counting occurrences, affected users, and versions. / 按指纹聚类原始崩溃事件，统计频次、受影响用户数与涉及版本。 |
| `render_triage_digest` | Render a concise Markdown triage digest highlighting top-impact crash groups and regression tags. / 生成简洁的 Markdown 分诊摘要，突出高影响崩溃聚类与回归提示。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_crash_group --list-tools

python -m src.mobile_crash_group --tool normalize_stacktrace --args '{"stacktrace":"NullPointerException: missing id\n  at com.example.app.OrderVC.load(OrderVC.kt:42)\n  at android.os.Handler.dispatchMessage(Handler.java:106)"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
