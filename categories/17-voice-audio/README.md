# 17. 语音与音频 / Voice & Audio

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/17-voice-audio/`).

- **Official Category ID**: `voice-audio`
- **Live Plugins in This Batch**: `25` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (25)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`audio-bit-budget`](./audio-bit-budget/) | 音频码率体积与播客托管带宽预算器 / Audio File-Size, Bitrate & Hosting Budget | `cloud_mcp` | `MIT` | 纯 Python 音频码率与托管带宽预算工具，精准估算 WAV 无损及 MP3/AAC/Opus/FLAC 体积、播客存储与流量成本、时 |
| [`audio-chapter-vtt`](./audio-chapter-vtt/) | WebVTT 章节轨生成与时间轴重叠质检器 / WebVTT Chapter Track & Cue-Overlap Linter | `cloud_mcp` | `MIT` | 纯 Python WebVTT 章节轨编译器与时间轴质检器，支持 JSON 章节转标准 WEBVTT、既有轨道解析、单调递增与总时长边界 |
| [`audio-cue-sheet-gen`](./audio-cue-sheet-gen/) | 音轨 CUE 表与播客章节编译器 / CUE Sheet & Multi-Track Chapter Compiler | `cloud_mcp` | `MIT` | 纯 Python 音轨 CUE 表与播客章节编译器，支持解析校验 .cue 文件（75fps 帧精度）、在 CUE/FFmetadata |
| [`audio-file-manifest`](./audio-file-manifest/) | 播客季播音频资产与发布清单质检器 / Podcast Season & Asset Release Manifest QA | `cloud_mcp` | `MIT` | 校验播客季播音频发布清单，检查剧集编号连续性、跨平台文件名规范、码率/采样率/声道一致性、封面尺寸规格以及排期断档风险。 |
| [`audio-lrc-to-ass`](./audio-lrc-to-ass/) | 歌词时间轴转 ASS 特效字幕工坊 / Timed Lyrics to Styled ASS Subtitle Forge | `cloud_mcp` | `MIT` | 将 LRC、增强型逐字 LRC（自动生成 \k 卡拉 OK 标签）与 SRT 字幕转换为带样式的 ASS 特效字幕，内置横竖屏分辨率预设 |
| [`audio-meta-inspector`](./audio-meta-inspector/) | 音频容器元数据质检器 / Audio Meta Inspector | `local_bridge` | `MIT` | 纯 Python 音频容器头部解析与质检工具，支持 WAV RIFF、FLAC STREAMINFO、MP3/ID3v2 与 Ogg 文 |
| [`audio-script-read`](./audio-script-read/) | 多语种配音脚本时长预算与精简助手 / Multilingual Narration Timing & Budgeter | `cloud_mcp` | `MIT` | 纯 Python 多语种配音脚本时长估算与预算工具，支持英/中/日/西语速模型、分段超时预警、目标时长对比与精确精简字数建议。 |
| [`audio-trim-plan`](./audio-trim-plan/) | 播客粗剪决策表与切片规划器 / Podcast Edit Decision List & Cut Planner | `cloud_mcp` | `MIT` | 基于保留/剪除区间生成帧级精确的播客编辑决策表（EDL），自动波纹偏移章节标记与 SRT 字幕时间轴，并校验无缝时间轴一致性。 |
| [`bilingual-sub-align`](./bilingual-sub-align/) | 双语字幕时间轴对齐与校时器 / Bilingual Subtitle Aligner & Timing Sync | `cloud_mcp` | `MIT` | 纯 Python 双语字幕处理工具，支持基于动态规划的 SRT/VTT 字幕对齐、线性漂移校时（a*t+b，支持锚点最小二乘拟合）、双轨 |
| [`chime-synth-kit`](./chime-synth-kit/) | UI 提示音与交互音效 WAV 合成套件 / UI Notification Chime & Earcon WAV Forge | `local_bridge` | `MIT` | 纯 Python 标准库 UI 提示音与交互音效合成套件，内置 success/warning/error/ping/boot/comp |
| [`dialogue-pace-map`](./dialogue-pace-map/) | 对话轮次交替与节奏热力可视化器 / Conversation Turn-Taking & Pacing Visualizer | `cloud_mcp` | `MIT` | 分析多人对话的轮次转移矩阵、接话间隙、重叠与打断、长独白峰值以及交替活跃度指数，并导出零 CDN 离线 SVG 对话时间轴热力图。 |
| [`episode-seo-titles`](./episode-seo-titles/) | 播客标题钩子与章节命名优化工坊 / Podcast Episode Title, Hook & Chapter Lab | `cloud_mcp` | `MIT` | 评估播客单集标题在各客户端的截断风险、关键词前置度与清晰度，审计章节命名节奏与长度，并生成双语社交媒体宣发文案包。 |
| [`lrc-karaoke-studio`](./lrc-karaoke-studio/) | LRC 歌词时间轴与卡拉 OK 工坊 / LRC Lyrics Sync & Karaoke Studio | `cloud_mcp` | `MIT` | 纯 Python LRC 与增强型 LRC 歌词工具，支持逐字时间标签解析、时间平移与变速校时、音节标签质检、双语歌词合并以及导出为 S |
| [`midi-scale-quant`](./midi-scale-quant/) | 音符事件量化与律动摇摆工坊 / Note Event Quantizer & Groove Swing Lab | `cloud_mcp` | `MIT` | 纯 Python 音符事件量化与律动处理工具，支持 1/4、1/8、1/16、1/32 及三连音网格量化、摇摆比例（Swing）、确定性 |
| [`podcast-ad-marker`](./podcast-ad-marker/) | 播客中插点与自然停顿定位器 / Podcast Mid-Roll & Natural Pause Marker | `cloud_mcp` | `MIT` | 结合带时间戳的播客转写文本与静音间隔，综合停顿长度、句末完整性与话题切换得分，定位最佳片头、中插与片尾广告插入点并避免打断语句。 |
| [`podcast-audio-spec`](./podcast-audio-spec/) | 播客与广播音频交付规格校验器 / Broadcast Delivery Audio Spec Validator | `local_bridge` | `MIT` | 纯 Python 播客与广播音频交付规格校验器，检测 WAV 采样率、位深、声道、时长、峰值/有效值、削波、直流偏置与首尾静音，对齐 A |
| [`podcast-chapter-cut`](./podcast-chapter-cut/) | 播客章节切分与亮点提取 / Podcast Chapter Cut | `cloud_mcp` | `MIT` | 基于主题漂移评分的时间戳逐字稿切分工具，可自动生成播客章节标记、Markdown 节目单、YouTube 章节列表及高光切片推荐。 |
| [`podcast-chapter-md`](./podcast-chapter-md/) | 播客章节多平台时间轴格式一键互转器 / Podcast Chapters to YouTube/JSON/VTT | `cloud_mcp` | `MIT` | 纯 Python 播客章节多格式互转器，在 Markdown 列表、视频简介时间戳、Podcasting 2.0 JSON 与 WebV |
| [`podcast-clip-pick`](./podcast-clip-pick/) | 播客金句高光片段与短视频切片提取器 / Transcript Viral-Clip & Quote Extractor | `cloud_mcp` | `MIT` | 在带时间戳的播客转写稿中按 30–90 秒窗口筛选高传播力金句高光片段，综合钩子强度与信息密度打分并导出切片 EDL 与归零 SRT/V |
| [`podcast-guest-kit`](./podcast-guest-kit/) | 播客嘉宾访谈提纲与准备包生成器 / Podcast Guest Prep Brief & Question Builder | `cloud_mcp` | `MIT` | 纯 Python 播客嘉宾准备包生成器，支持编排嘉宾简介与访谈简报、分时段问题弧线校验、远程录制技术清单以及双语录后致谢与宣发文案包。 |
| [`podcast-intro-mix`](./podcast-intro-mix/) | 纯 Python 音频片头片尾闪避混音器 / Pure-Python WAV Intro/Outro Ducking Mixer | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 混音器，支持人声驱动的背景音乐自动闪避（Sidechain Ducking）、等功率交叉淡化、播客片头 |
| [`podcast-loudness-qa`](./podcast-loudness-qa/) | 音频响度与动态范围质检估算器 / Audio LUFS & Dynamic Range QA Estimator | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 音频响度质检工具，支持 K 加权 LUFS 响度估算、波峰因数、真峰值余量、立体声平衡与相位相关性、静 |
| [`podcast-rss-diff`](./podcast-rss-diff/) | 播客 RSS 订阅源版本差异与回归检测器 / Podcast Feed Snapshot Diff & Regression | `cloud_mcp` | `MIT` | 纯 Python 离线播客 RSS 订阅源版本差异与回归检测器，识别新增/删除单集、GUID 变更、音频地址/时长异常及频道元数据回退。 |
| [`podcast-rss-lint`](./podcast-rss-lint/) | 播客 RSS 订阅源与剧集质检器 / Podcast RSS & Episode Feed Auditor | `cloud_mcp` | `MIT` | 基于标准库 ElementTree 的离线播客 RSS XML 质检器，校验频道与 iTunes 元数据、剧集 GUID 唯一性、enc |
| [`podcast-rss-merge`](./podcast-rss-merge/) | 多档播客订阅源聚合与去重质检器 / Multi-Show Podcast Feed Aggregator & QA | `cloud_mcp` | `MIT` | 纯 Python 离线多档播客 RSS XML 聚合与质检工具，支持按时间倒序合并、节目前缀标记、GUID 与音频链接去重、统计摘要及  |
