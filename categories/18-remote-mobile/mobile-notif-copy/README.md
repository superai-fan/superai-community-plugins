# mobile-notif-copy

**iOS/Android Push Copy Truncation & CTA QA / 移动端推送标题截断与行动号召审计器**

Pure Python 3.12 stdlib plugin that measures true CJK + Latin visual column width (`unicodedata.east_asian_width`) for push notification titles, subtitles, bodies, and CTA labels. Previews truncation across iOS Lock Screen and Android shade budgets, flags hype/spam patterns (excessive exclamation marks, ALL-CAPS), validates CTA clarity, and generates zero-CDN HTML preview cards.

纯 Python 3.12 标准库插件：基于 `unicodedata.east_asian_width` 计算中英文真实显示宽度，模拟 iOS 锁屏与 Android 通知栏截断效果，检测感叹号堆砌/全大写噪音，校验行动号召按钮文案并生成零 CDN HTML 预览卡片。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_push_copy` | Audit title, subtitle, body, and CTA labels for width truncation, spammy casing, and clarity score. / 审计推送标题、副标题、正文与 CTA 文案的截断风险、噪音模式与清晰度评分。 |
| `preview_surface_widths` | Render truncated EN/ZH previews across iOS compact/expanded and Android compact/expanded surfaces. / 预览文案在 iOS 与 Android 折叠/展开通知面的精确截断结果。 |
| `measure_display_width` | Compute exact Latin/CJK column width and approximate px width for a notification string. / 计算字符串的中英文等宽列数与近似像素宽度。 |
| `render_notif_preview_html` | Generate a zero-CDN escaped mobile notification preview card in HTML. / 输出严格转义且零 CDN 的移动端通知预览 HTML 卡片。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_notif_copy --list-tools

python -m src.mobile_notif_copy --tool audit_push_copy --args '{"title":"Order #42 shipped","body":"Your package arrives tomorrow morning.","cta_label":"Track"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
