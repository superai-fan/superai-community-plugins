# 17. 语音与音频 / Voice & Audio

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/17-voice-audio/`).

- **Official Category ID / 官方分类 ID**: `voice-audio`
- **Live Plugins / 收录插件数**: `77` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (77)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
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
| [`podcast-rss-size`](./podcast-rss-size/) | 播客 RSS 体积上限与历史剧集裁剪规划器 / Podcast Feed Byte-Size & Episode Cap QA | `cloud_mcp` | `MIT` | 纯 Python 离线播客 RSS 体积审计与裁剪规划器，对照平台 512KB-1MB 限制检测字节超限、定位膨胀的 HTML 节目简介 |
| [`podcast-rss-tags`](./podcast-rss-tags/) | 播客标准命名空间与节目分类标签审计器 / Apple/Spotify Podcast Namespace Tag QA | `cloud_mcp` | `MIT` | 纯 Python 离线播客 RSS 命名空间质检器，校验 Apple iTunes 与 Podcasting 2.0 规范标签（分类、分 |
| [`podcast-sched-op`](./podcast-sched-op/) | 播客排期节奏与存稿缓冲规划器 / Podcast Publishing Cadence & Buffer Planner | `cloud_mcp` | `MIT` | 规划播客录制/剪辑/质检/发布全流程排期，支持周更/双周更/月更节奏计算存稿缓冲周数、节假日顺延影响以及制作管线瓶颈预警。 |
| [`podcast-show-pack`](./podcast-show-pack/) | 播客节目单时间戳与摘要打包器 / Podcast Show Notes, Timestamps & SEO Pack | `cloud_mcp` | `MIT` | 纯 Python 播客节目单打包器，将转写稿与章节信息编译为 Markdown/HTML 节目单、规范时间戳索引、精彩金句摘录、SEO  |
| [`speech-cue-teleprom`](./speech-cue-teleprom/) | 提词器节奏与口播分镜计时工坊 / Teleprompter & Cue-Sheet Timing Studio | `cloud_mcp` | `MIT` | 纯 Python 提词器与口播分镜计时工具，支持中英文 WPM/CPM 节奏计算、停顿/重音/幻灯片切换标记、目标时长拟合、长难句换气审 |
| [`speech-filler-stat`](./speech-filler-stat/) | 口播赘词语速与表达清晰度评分器 / Speech Disfluency, Pace & Clarity Scorer | `cloud_mcp` | `MIT` | 分析中英文口播转写文本的口头禅密度、重复短语与结巴、WPM/CPM 语速波动、句式复杂度与清晰度评分，并支持多次排练对比追踪。 |
| [`speech-script-pace`](./speech-script-pace/) | 口播脚本语速与提词分析器 / Speech Script Pace | `cloud_mcp` | `MIT` | 中英文口播与播客脚本节奏分析工具，支持 WPM/CPM 时长估算、气口停顿标记注入、数字读法与绕口令检查以及提词器分屏卡片切分。 |
| [`speech-srt-split`](./speech-srt-split/) | 词级时间戳转精排 SRT/VTT 字幕编译器 / Word-Timestamp JSON to SRT/VTT Compiler | `cloud_mcp` | `MIT` | 将 ASR 词级时间戳 JSON 编译为均衡、遵循标点与停顿边界的 SRT/WebVTT 字幕，控制每行字数、行数、CPS 阅读速度并避 |
| [`srt-merge-lines`](./srt-merge-lines/) | 碎裂短字幕智能合并与停顿平滑器 / Over-Fragmented Subtitle Cue Consolidator | `cloud_mcp` | `MIT` | 纯 Python 碎裂短字幕合并器，将同一句内过于零碎的高频短字幕智能合并为易读条目，严守最大时长、字数、CPS、停顿与说话人边界。 |
| [`srt-merge-split`](./srt-merge-split/) | 多段字幕按时长拆分与无缝拼接器 / Multi-Part Subtitle Splitter & Offset Joiner | `cloud_mcp` | `MIT` | 支持按最大时长或指定章节标记拆分 SRT/VTT 字幕并可选重置时间轴起点，将多段分卷字幕按累计偏移无缝拼接，以及整体精确平移时间轴。 |
| [`srt-overlap-fix`](./srt-overlap-fix/) | 字幕时间轴重叠冲突与极短间隙自动修复器 / Subtitle Timestamp Overlap & Gap Fixer | `cloud_mcp` | `MIT` | 纯 Python SRT/WebVTT 字幕时间轴修复器，自动检测并修复重叠冲突、吸附极短间隙、保底最小时长，并输出逐条修改差异清单。 |
| [`srt-prof-format`](./srt-prof-format/) | 广播级字幕断行标点与双行平衡精修器 / Broadcast Caption Line-Break & Styling QA | `cloud_mcp` | `MIT` | 纯 Python 广播级字幕断行与样式质检器，支持拉丁文 42 字符/中文 16 字上限校验、下宽上窄金字塔双行平衡与悬空介词避让。 |
| [`srt-profanity-qa`](./srt-profanity-qa/) | 广播字幕敏感词合规筛查与脱敏器 / Broadcast Subtitle Compliance & Masking | `cloud_mcp` | `MIT` | 纯 Python SRT/WebVTT 字幕合规筛查与脱敏器，支持基于用户自定义词表的精确/边界匹配、上下文摘录、分级报告及多种掩码替换 |
| [`srt-shift-stretch`](./srt-shift-stretch/) | 双锚点字幕偏移与帧率漂移线性校准器 / Two-Point Subtitle Drift Linear Calib | `cloud_mcp` | `MIT` | 纯 Python 双锚点字幕线性校准器，根据两个对齐锚点或标准 PAL/NTSC 帧率比例求解 t' = a*t + b，一键修复整份  |
| [`srt-speaker-stat`](./srt-speaker-stat/) | 字幕多说话人发言时长与轮转分析器 / SRT/VTT Multi-Speaker Talk-Time Analytics | `cloud_mcp` | `MIT` | 纯 Python SRT/WebVTT 多说话人发言分析器，统计发言时长占比、语速 WPM、轮转切换矩阵、快速抢话次数与基尼均衡度指数。 |
| [`srt-vtt-studio`](./srt-vtt-studio/) | SRT/WebVTT 字幕转换工坊 / SRT VTT Studio | `cloud_mcp` | `MIT` | 双向 SRT、WebVTT、纯文本与 JSON 字幕格式转换工具，支持时间轴平移/拉伸、中英宽字符自动换行优化及双语字幕轨合并。 |
| [`ssml-speech-craft`](./ssml-speech-craft/) | SSML 韵律与口播标注生成器 / SSML Prosody & Speech Script Builder | `cloud_mcp` | `MIT` | 安全 XML 转义的 SSML 语音合成标注工具，支持停顿、重音、语速/音高/音量韵律控制、say-as 读法、音素提示、中英文口播时长 |
| [`sub-color-style`](./sub-color-style/) | 字幕配色描边与背景盒无障碍审计器 / Accessible Subtitle Styling & Contrast QA | `cloud_mcp` | `MIT` | 基于 WCAG 2.1 相对亮度对比度评估字幕文字、描边与半透明背景盒在明暗视频画面上的可读性，提供修复建议并导出 WebVTT ::c |
| [`sub-cps-heatmap`](./sub-cps-heatmap/) | 字幕阅读速度分布热力与超速标红器 / Subtitle Reading-Speed Heatmap & QA | `cloud_mcp` | `MIT` | 纯 Python SRT/WebVTT 字幕阅读速度质检与热力图工具，计算逐条 CPS/WPM 与分位统计、标红超速条目，并渲染零依赖纯 |
| [`sub-speaker-tag`](./sub-speaker-tag/) | 无障碍字幕说话人标注与音效提示质检器 / Subtitle Speaker-Label & Hearing-A11y QA | `cloud_mcp` | `MIT` | 纯 Python SDH/CC 无障碍字幕质检器，检测说话人标签一致性、音效提示格式（如 [music]）、斜体标签闭合以及双人对话短横 |
| [`subtitle-lang-diff`](./subtitle-lang-diff/) | 双语字幕行数长度比与漏译质检器 / Bilingual Subtitle Line-Count & Ratio QA | `cloud_mcp` | `MIT` | 纯 Python 双语 SRT/WebVTT 字幕质检器，检测源语言与译文轨道的条数一致性、时间轴偏差、中英文长度比异常、漏译与标点对齐 |
| [`subtitle-qa-checker`](./subtitle-qa-checker/) | 字幕质量审计与自动修复器 / Subtitle QA Checker | `cloud_mcp` | `MIT` | 字幕质量审计与修复工具，自动检测阅读速度 CPS 超标、时间轴重叠或负数、行宽与行数溢出、孤立短词及标点规范问题，提供综合评分与安全自动 |
| [`subtitle-read-qa`](./subtitle-read-qa/) | 字幕阅读速度与智能断行精排器 / Subtitle CPS/WPM Readability & Line Breaker | `cloud_mcp` | `MIT` | 纯 Python SRT/VTT 字幕可读性质检与精排工具，支持 CPS/WPM 阅读速度检测、中英文等宽视觉行长、两行平衡度、镜头切换 |
| [`subtitle-sync-qa`](./subtitle-sync-qa/) | 多语种字幕同步偏移与缺口审计器 / Multi-Language Subtitle Sync & Gap Auditor | `cloud_mcp` | `MIT` | 对照参考轨审计多语种 SRT/VTT 字幕包的时间戳漂移、线性偏移斜率、漏译/多余字幕条目、超短闪帧以及时长比例异常。 |
| [`superai-voice-input`](./superai-voice-input/) | SuperAI 语音输入转写引擎 / SuperAI Voice Input | `hybrid` | `MIT` | 净室纯标准库音频检测、能量 VAD 语音切片、兼容 SenseVoice/Whisper 的本地与云端语音转写请求构建及 SRT/VTT |
| [`superai-voice-tts`](./superai-voice-tts/) | SuperAI 语音朗读合成引擎 / SuperAI Voice TTS | `hybrid` | `MIT` | 净室双语长文本断句切分器、多音色预设路由、兼容标准接口的 TTS 合成请求构建及离线 WAV 提示音生成引擎。 |
| [`transcript-diarizer`](./transcript-diarizer/) | 会议转写分轨与口语精修器 / Meeting Transcript Diarizer & Cleaner | `cloud_mcp` | `MIT` | 面向双语会议转写文本的口语精修与分析插件，支持中英文口头禅清理、术语表归一化、同说话人语句合并、发言占比与打断统计以及带时间戳的待办事项 |
| [`transcript-qa-wer`](./transcript-qa-wer/) | 语音转写词错率 WER/字错率 CER 评测器 / ASR Transcript WER, CER & Diff Evaluator | `cloud_mcp` | `MIT` | 纯 Python 语音转写评测器，支持中英文词错率 WER、字错率 CER、替换/删除/插入 Levenshtein 拆解、批量评测汇总 |
| [`voice-breath-guide`](./voice-breath-guide/) | 口播气口停顿与重音节奏标注器 / Narration Script Breath, Pause & Stress Map | `cloud_mcp` | `MIT` | 根据句长与语速为口播脚本自动插入气口与换气标记（/、//），检测易嘴瓢的绕口令音簇，审计连续长段体能负荷并标注建议重音词。 |
| [`voice-cast-script`](./voice-cast-script/) | 多人有声剧台本与角色分工编译器 / Multi-Speaker Audio Drama Script Compiler | `cloud_mcp` | `MIT` | 解析 Fountain/Markdown 多人有声剧台本（支持场次、音效与舞台提示），校验配音演员角色表，统计各角色台词字数与时长，并生 |
| [`voice-glossary-ipa`](./voice-glossary-ipa/) | 专有名词发音词典与音标标注器 / Pronunciation Lexicon & Phoneme Hint Manager | `cloud_mcp` | `MIT` | 管理 TTS 专有名词发音覆写（IPA 音标/别名/谐音），扫描脚本中的英文多音同形词与大写缩写，安全标注文本或 SSML，并导出 W3 |
| [`voice-pacing-svg`](./voice-pacing-svg/) | 口播语速波动与停顿热力纯 SVG 工坊 / Speech Cadence & Pause Heatmap SVG Lab | `cloud_mcp` | `MIT` | 纯 Python 口播语速与停顿节奏分析工坊，基于带时间戳的字幕或 JSON 计算分窗 WPM/CPM 语速与停顿密度，并输出零外部依赖 |
| [`voice-pronoun-qa`](./voice-pronoun-qa/) | 口播稿数字日期单位规范化展开器 / Script Numbers, Units & Dates Normalizer | `cloud_mcp` | `MIT` | 纯 Python TTS 与口播稿规范化工具，自动识别并展开货币、ISO 日期、百分比、版本号、数据容量等符号（如 $1.2M、2026 |
| [`voice-script-diff`](./voice-script-diff/) | 配音脚本修订与补录清单追踪器 / Voiceover Script Revision & Pickup Tracker | `cloud_mcp` | `MIT` | 比对前后两版配音脚本，自动生成棚录补录清单（新增/修改/删除台词）、可保留旧版音轨 ID 列表、中英文时长变化、词级差异高亮与补录工时成 |
| [`wav-dither-bit`](./wav-dither-bit/) | 纯 Python WAV 位深转换与 TPDF 抖动器 / Pure-Python WAV Bit-Depth & TPDF Dither | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 位深转换工具，支持 24/16/8-bit PCM 量化、确定性 TPDF/RPDF 抖动、量化噪声信 |
| [`wav-dsp-lab`](./wav-dsp-lab/) | 纯 Python WAV 音频处理与合成实验室 / Pure-Python WAV DSP & Tone Lab | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 音频处理工具，支持音调与提示音合成、峰值/RMS 归一化、淡入淡出、窗函数 FIR 低通/高通滤波、单 |
| [`wav-echo-reverb`](./wav-echo-reverb/) | 纯 Python WAV 延迟回声与梳状混响器 / Pure-Python WAV Delay, Echo & Comb FX | `local_bridge` | `MIT` | 纯 Python PCM WAV 延迟回声与梳状混响处理器，支持 BPM 节拍同步、拍击回声、干湿比混合、尾音延展及软削波保护。 |
| [`wav-eq-biquad`](./wav-eq-biquad/) | 纯 Python 双二阶参量均衡与高通滤波器 / Pure-Python Biquad Peaking/Shelf Audio EQ | `local_bridge` | `MIT` | 纯 Python RBJ 双二阶滤波与参量均衡工具，支持 WAV 高通、低通、高低架与峰值均衡处理、频响表计算及峰值防削波保护。 |
| [`wav-fade-splice`](./wav-fade-splice/) | 纯 Python WAV 无缝交叉淡化拼接器 / Pure-Python WAV Crossfade & Multi-Join | `local_bridge` | `MIT` | 纯 Python PCM WAV 多片段无缝拼接器，支持线性与等功率正弦/余弦交叉淡化、静音间隔插入、采样率/位深一致性校验与拼接时间轴 |
| [`wav-gen-noise`](./wav-gen-noise/) | 纯 Python 白噪粉噪棕噪专注音 WAV 合成器 / Pure-Python White/Pink/Brown Noise WAV | `local_bridge` | `MIT` | 纯 Python 确定性随机种子 PCM WAV 噪音合成器，支持白噪、Voss-McCartney 粉噪与布朗噪专注音生成、淡入淡出包 |
| [`wav-highpass-hum`](./wav-highpass-hum/) | 纯 Python WAV 电源交流哼声陷波与直流去除器 / Pure-Python WAV Mains Hum & DC Notch Lab | `local_bridge` | `MIT` | 纯 Python PCM WAV 交流哼声与直流去除工具，通过 Goertzel 算法检测 50/60 Hz 工频及谐波，级联 RBJ  |
| [`wav-loop-seam-qa`](./wav-loop-seam-qa/) | 音频无缝循环切点与爆音质检器 / Seamless Audio Loop Point & Click Auditor | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 无缝循环质检工具，通过过零点对齐、斜率相位连续性与边界跳变评分定位无爆音循环切点，并支持渲染交叉淡化无 |
| [`wav-mono-stereo`](./wav-mono-stereo/) | WAV 声道平衡相位与中侧分析实验室 / WAV Channel Balance, Phase & Mid-Side Lab | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 立体声分析实验室，支持左右声道 RMS 平衡、相位相关系数、Mid/Side 中侧能量比、立体声宽度评 |
| [`wav-noise-gate`](./wav-noise-gate/) | 纯 Python WAV 噪声门与动态压缩器 / Pure-Python WAV Noise Gate & Compressor | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 噪声门与软拐点动态压缩器，支持阈值/启动/保持/释放/底噪衰减控制、增益压缩统计以及一体化人声动态处理 |
| [`wav-pitch-detect`](./wav-pitch-detect/) | 纯 Python 自相关基频检测与音高标定器 / Pure-Python Autocorrelation Pitch Tracker | `local_bridge` | `MIT` | 纯 Python PCM WAV 归一化自相关基频 (F0) 检测与音高标定器，输出最近乐理音名、音分偏差、音准稳定性统计及有声帧占比。 |
| [`wav-pitch-shift`](./wav-pitch-shift/) | 纯 Python WAV 变速重采样与音高实验室 / Pure-Python WAV Resample & Speed Lab | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 重采样与变速实验室，支持线性与三次 Catmull-Rom 插值进行采样率转换（48k/44.1k/1 |
| [`wav-rms-timeline`](./wav-rms-timeline/) | 纯 Python WAV 分段响度包络与 CSV 导出 / Pure-Python WAV Loudness Envelope & CSV | `local_bridge` | `MIT` | 纯 Python PCM WAV 分段响度包络分析器，计算分窗 RMS/峰值 dBFS、识别削波 burst 与低电平掉音，支持 CSV |
| [`wav-silence-trim`](./wav-silence-trim/) | WAV 静音裁剪与响度分析 / WAV Silence Trim | `local_bridge` | `MIT` | 纯 Python 标准库 PCM WAV 分析与处理工具，支持 RMS dBFS 响度测量、静音段检测、裁剪规划与执行、峰值归一化及淡入 |
| [`wav-spectrum-peek`](./wav-spectrum-peek/) | 纯 Python 音频频谱与基频分析实验室 / Pure-Python DFT Audio Spectrum & Pitch Lab | `local_bridge` | `MIT` | 纯 Python 标准库 WAV 音频频谱分析实验室，支持汉宁窗 FFT/DFT 七频段能量统计、频谱质心/平坦度/滚降频率、基频与过零 |
| [`wav-stereo-pan`](./wav-stereo-pan/) | 纯 Python WAV 等功率声像定位与多轨混音 / Pure-Python WAV Constant-Power Pan & Mix | `local_bridge` | `MIT` | 纯 Python 等功率立体声声像定位器（cos/sin 声像律）与多轨 PCM WAV 干声混音器，支持逐轨增益、静音、声像摆位与软削 |
| [`wav-tone-sweep`](./wav-tone-sweep/) | 纯 Python 扫频与音频测试信号 WAV 合成器 / Pure-Python Chirp, Sine & Test-Tone WAV | `local_bridge` | `MIT` | 纯 Python PCM WAV 音频测试信号合成器，支持线性/对数扫频、DTMF 双音多频序列、立体声左右声道识别信号与单音谐波失真  |
| [`wav-trim-silence`](./wav-trim-silence/) | 纯 Python WAV 静音切段与片段清单器 / Pure-Python WAV Auto-Split by Silence | `local_bridge` | `MIT` | 纯 Python PCM WAV 静音检测与切段工具，基于 RMS 能量输出非破坏性片段清单、静音区间表、安全边距裁剪统计，并支持按清单 |
