# DuckNest 字标字体参考

字标与正文的字体分开选择。当前页面正文仍使用 Source Sans 3，日期使用 EB Garamond；本记录不将菜单字体识别结果当作游戏字标字体。

## 当前文章标题：鸿蒙黑体 Medium

2026-12-12，作者将候选限定为 OPPO Sans、阿里巴巴普惠体和鸿蒙黑体，本次采用 HarmonyOS Sans SC Medium。范围包含首页首篇及后续预览标题，以及点进文章后的主标题汉字；不改变文章文本，不扩大到正文段落或正文小标题。英文、数字、标点继续使用现有字体，Trajan 字标、Gotham 导航与页脚、EB Garamond 日历保持原设置。

完整原始字库保存为 `media/fonts/HarmonyOS_Sans_SC_Medium.ttf`，来自 [OpenHarmony 官方资源仓库](https://github.com/openharmony/resources/blob/master/fonts/HarmonyOS_Sans_SC_Medium.ttf)，内部名称 HarmonyOS Sans SC Medium、版本 1.0、字重 500。文件校验和见 `config/fonts.json`。CSS 用汉字 Unicode 范围限定应用，并关闭合成加粗，保留原生 Medium 笔画；英文标题原有的真实可变字重仍有效。

文章详情同时支持元信息生成的主标题和 Markdown 中已有的一级主标题。字库不做子集化或格式转换；普通构建从仓库导入完整 TTF，浏览器使用 `font-display: swap`，加载期间可正常阅读。字体约 8.23 MB，首次加载比子集网页字体大，后续访问可复用缓存。字体的原始许可及发布副本一并保存。后面的游戏字体调查仅作为历史设计记录。

| 使用位置 | 字体线索 | 依据与确定程度 |
| --- | --- | --- |
| 新小岛工作室字标 | Snasm | 字体设计师 Raymond Larabie 明确记录小岛的公司取得过 Snasm 授权；字标识别讨论也指向 Snasm。三项中来源最直接。 |
| MGSV 标题 | Gotham | 多处字体识别资料指向 Gotham，具体字重有 Medium / Bold 两种说法；不把某一字重写成官方确认。 |
| Death Stranding 片名、人物名牌 | Sackers Gothic | 字体识别资料指向 Sackers Gothic；Light / Medium 的具体使用仍应结合实物比较，不宣称为制作方公布的规范。 |

出处：

- [Snasm 设计师自述](https://typodermicfonts.com/between-the-lines/stories/snasm/)
- [小岛工作室字标识别讨论](https://www.dafont.com/forum/read/250410/new-kojima-productions-logo)
- [MGSV 字标识别讨论](https://www.dafont.com/forum/read/156482/metal-gear-solid-v-font)
- [MGSV 标题设计工作室 Prologue 的项目记录](https://prologue.com/portfolio-item/metal-gear-solid-v/)
- [Death Stranding 字体识别汇总](https://www.simplebuthow.com/fonts-in/death-stranding/death-stranding-2019/)
- [Sackers Gothic 字体厂商页面](https://www.myfonts.com/collections/sackers-gothic-font-monotype-imaging/)

## 当前选择

作者提供 Trajan Pro Regular 与 Bold 原始文件，并已保存到 `media/fonts/`。实际对照后，页眉字标选用 Regular，常规字重、象牙色、适当字距、保持单行；Bold 作为源素材保留，不参与当前发布。字号随屏幕缩小，以保留手机上的品牌和日期两栏。正文、导航与日历分别使用下文约定的字体。

Trajan 基于罗马碑刻字形，是以大写形态为主的展示字体；已在浏览器用作者提供的文件确认，输入 `DuckNest` 时，小写字母呈现小型大写，D、N 较高。品牌字符串、无障碍标签和页面标题仍保留 `DuckNest` 的大小写。

[Adobe 的 Trajan 说明](https://fonts.adobe.com/fonts/trajan)介绍了其碑刻来源与展示用途。Trajan 是此次博客的选择，不宣称为小岛作品使用的字体。页面通过本地相对路径导入原始 Regular 文件，首屏预加载同一文件；构建不依赖在线字体服务或系统安装的 Trajan。来源和文件标识见 `config/fonts.json`。

## 导航与页脚：Gotham Medium

作者提供 `media/fonts/Gotham Medium.otf`，实际文件内部名称为 Gotham Medium / Gotham-Medium。当前使用该文件，CSS 名称为 `DuckNest Gotham`，以 500 字重用于导航英文和页脚。`THAT AGONY IS YOUR TRIUMPH` 作为页脚中间的全大写句子显示，页眉字标下方不放副标题。共用布局使各页面的导航、页眉和页脚一致。

使用范围已经收窄：文章正文、摘要、标签、列表日期和文章标题的英文继续使用 Source Sans 3；文章预览及详情主标题的汉字使用上文的 HarmonyOS Sans SC Medium，其余中文维持系统字体回退。大号 DuckNest 字标继续使用 Trajan Pro Regular，Eora 日期继续使用 EB Garamond，不将整页文字切换为 Gotham。

字体通过 CSS 相对路径导入，随构建产物发布；不使用系统本地字体检测或远端字体链接。来源和文件标识已写入 `config/fonts.json`，原始字库不作转换或修改。

字体家族参考：[Hoefler&Co. 官方入口](https://www.typography.com/fonts/gotham/styles/gotham)、[MyFonts 的 Gotham 页面](https://www.myfonts.com/collections/gotham-font-hoefler-and-co/)。这些页面用于说明字体家族，不代表作者提供文件的下载来源。

## 文章预览标题汉字：新映画（因缺字撤回）

2026-12-12，作者在实机字幕对比后选择 B 方案：MGSV 日版同款「新映画」的中文补字字形。这里的 B 是方案编号；原字体线索为 Fontworks 的 New Cinema A / `FOT-NewCinemaA Std D`，不是字体家族中的 New Cinema B。

应用范围为 `PostSummary.astro` 的首篇标题及后续文章预览标题中的汉字。英文、数字、正文、500 字摘要、标签、导航、页脚与 Eora 日历维持现有字体，不将标题文本转为繁体，也不把文字替换成截图。

资料与样本：

- [feya 的 MGSV 字体补完原帖](https://bbs.3dmgame.com/thread-5871707-1-1.html)：区分菜单字体与字幕字体，说明新映画的繁体补字过程。游戏字幕字库为 `KanjiFont.ffnt`，不能直接作为网页字体引用。
- [feya 的汉化文本与显示参数研究](https://bbs.3dmgame.com/thread-5906090-1-1.html)：本次对比图的原始出处。
- [选定的 B 方案实机截图](https://att.3dmgame.com/att/forum/201907/24/163058ap33i2110l02uurz.jpg)。
- [Fontworks / Monotype 原字体介绍](https://fontworks.co.jp/fontsearch/NewCinemaAStd-D/)与 [LETS 字体条目](https://lets.fontworks.co.jp/fonts/305)：原版为日本语 JIS X 0208 字库，不能据此认定简体汉字完整覆盖。

2026-12-12 已从 [MGSV-CHT-Patch 的日版同款高清字幕字库](https://github.com/victordou/MGSV-CHT-Patch/blob/main/MGSVTPP/patch/00/Assets/tpp/font_hd/KanjiFont.ffnt) 读取 3,089 个字形。文件 SHA-256 为 `69941d7ac36b7a2cb5910ba59d7044cfcc117bb13e387fdd9326c05870f0e667`。当时首页 107 种汉字仅覆盖 66 种，缺少 41 种：`为么乐从会决刘别吟呻园妈学将恋慈戏战拟数无时机梦楼测点着纯线结给见记评谈转载遐门风`。

作者明确决定因缺字不再使用这条路线，转换试验停止；未生成或接入新映画网页字体。原始试验文件只留在可清理的 `.work/font-conversion/`，不参与构建。随后调查了小岛其他游戏的中文字体，记录如下；当前使用上文的鸿蒙黑体。不得把日文字库当成完整简体字库，也不得以繁体替换文章原文。

## 后续中文字体调查（未采用）

2026-12-12 调查《死亡搁浅》及其他小岛作品后，尚未确认可直接取得、且简体覆盖完整的其他作品官方中文字体。不能把英文 Logo / UI 字体识别结论套用到中文。

- 《死亡搁浅》：一位[实际提取字库的作者](https://www.reddit.com/r/DeathStranding/comments/13r3lik/death_stranding_custom_made_fonts/)报告包含 SST、Eurostile、Cinema Letter 及专用英数字体；这是作者报告，不是官方字体规范。[森泽 CinemaLetter 官方页面](https://www.morisawa.co.jp/fonts/specimen/detail/366)明确标注日语，[官方字样册](https://www.morisawa.co.jp/topic/specimenbook/mf2025-2026.pdf)列为 Adobe-Japan1-3。因此不能据此当作完整简体字体接入。游戏实际简体界面字体名称仍未确认。
- 文鼎 UD 晶熙黑：feya 的 [2025-04-15 简体字库演示](https://www.youtube.com/watch?v=5HMR7ZuoBgs)明确写明，MGSV 民间替换方案界面采用 EB 字重，英文搭配 Rodin ProN DB。这是汉化作者选用，不能标成小岛官方中文原字体。[文鼎官方字样](https://www.arphic.com.cn/ar-jing-xi-hei/)及[字体目录](https://ifontcloud.com/index/font_intro.jsp?country=CN&family_font_id=1495173531871&lang=zh&language_id=3&style_id_string=20)可供选型；应选简体 GB / G30 产品，并用取得的实际文件核验标题覆盖。
- 义启「辣条味の仙女」：同一演示用于字幕，作者认为接近新映画但笔画、大小和间距不够规整。[官方页面](https://www.17font.com/font/detail/600ef37148424e1587821ef2cd447f12.html)标注 GB2312-80。仅作为手写字幕风候选，并非游戏原生字体，也未核验实际字库。

以上游戏字体仅为调查记录，均未购买或接入。
