# 前端重建与交付规范

`blog-source` 必须保存重建博客前端所需的全部输入。换电脑、移动工作目录或更换生成器后，文章和素材仍由 Git 管理；取得一个完整的源码版本并安装匹配的工具与依赖，就能生成可独立发布的静态网站。

这是长期维护约定。每次内容、页面或构建工具的修改都必须保持这一能力。

## 重建需要保存什么

| 输入 | 仓库中的位置与约定 |
| --- | --- |
| 文章、关于页与元信息 | `content/`；使用普通 Markdown，固定日期和 slug 明确保存在源文件中 |
| 文章配图 | 与 Markdown 放在同一目录或其子目录，引用相对于 Markdown 所在位置解析 |
| 友链与头像 | `content/friends/index.md` 与同目录 `thumbnails/`；`/links/` 直接渲染 Markdown |
| 共用素材 | `media/`，包括占位图和 logo；需要发布的静态附件放在 `site/public/` |
| 本地音频 | `data/audio/`；构建原样复制到 `dist/audio/`，Markdown 通过 `[[audio:文件名.mp3]]` 引用 |
| 页面与交互 | `site/` 内的模板、样式、脚本、日期表及换算代码 |
| 数据和配置 | `data/`、`config/`；包括本地数据快照、同步配置和显示配置 |
| 收藏库格式 | `schemas/bangumi/`；JSON 格式与 SQLite 导出表结构，配合 `tools/bangumi.py` 离线校验和重建 |
| 构建与检查 | `tools/`、`Makefile`、`astro.config.mjs`、`tsconfig.json` |
| 测试输入 | `tools/fixtures/`；只在测试构建中加载，日常文章目录保持独立 |
| 版本与依赖 | `.node-version`、`.uv-version`、`.python-version`、`tools/checksums.txt`、`package.json`、`package-lock.json` |
| 使用约定 | `AGENTS.md`、`README.md`、`docs/` |

新增图片、字体、数据或组件时，相关源文件必须与引用它们的代码一起提交。文件路径不得依赖某台电脑的用户名或目录布局。

文章标题的鸿蒙黑体使用 `media/fonts/HarmonyOS_Sans_SC_Medium.ttf` 完整原文件；来源与校验和在 `config/fonts.json`。原始许可在 `media/fonts/HarmonyOS-Sans-LICENSE.txt`，发布副本在 `site/public/fonts/`。重建不需要下载或重新转换字体，也不依赖 `.work/font-conversion/` 中已停止的 MGSV 字库试验。

`make build` 在内容检查前先运行批量模式的 `make image`。它递归扫描 `content/posts/`（含草稿），只原位替换超过 3,000,000 字节的图片，保留文件名、格式与正文引用。合规图片不会重写。压缩失败会保留失败文件并报告路径，构建停止。`tools/compress-image.mjs` 和 `tools/lib/image-batch.mjs` 随源码保存，复用已锁定的 `sharp`，无需网络。单独运行 `make image INPUT=... OUTPUT=...` 仍生成独立副本。`make check`、`make smoke` 与直接调用 `npm run build` 保留只读检查。`make smoke` 验证构建顺序，并在临时目录中测试批量替换、大小边界、动画、失败保留及单图模式。

文章正文、手写主题标签和作品关联独立于 Astro，沿用 `tags: [游戏, 随笔]`、`bgm: [12345, 67890]`。编译阶段只读取源内容。单张源码图片及发布图片上限为 3,000,000 字节。引用的本地图片缺失或大小写不匹配时，终端输出 `[图片提示]` 并用仓库中的 `media/shared/cute-carlotta-placeholder.jpg` 替代，不中断构建；越界路径、超限或损坏图片以及其他数据错误仍按原规则处理。

缺图逻辑由 `site/lib/image-fallback.mjs` 和 `site/lib/image-fallback-integration.mjs` 保存，覆盖 Markdown 正文／引用式图片、HTML 图片、封面、友链及 Bangumi 缩略图。`build`、开发预览和静态预览启动均离线扫描源码并报告原始引用。缺图回退本身不会改写 Markdown、JSON 或源图片，也不会联网补图。占位素材随源码保存，构建会生成 HTML 图片使用的 `dist/_images/cutecarlotta.jpg`；开发服务器提供同一路径，静态站点不依赖本机服务。浏览器加载失败的图片也有统一回退。未提供可选封面或缩略图路径时保持原有空值含义。

图片文件清单、大小、修改时间与回退代码纳入文章内容缓存摘要，预览监听图片新增、移除和修改；补回原图或删除旧图后无需手动清缓存。`make serve` 只预览已有产物，源码变化需先重新构建；`tools/warn-images.mjs` 在 Astro 启动或复用服务器之前打印提示，避免提示只落在后台日志里。`make smoke` 验证缺失封面、正文、引用式、根路径和 HTML/srcset 图片的输出，并测试图片恢复、大小写、Bangumi 各类缩略图以及保留原引用。独立重建仍只使用可纳入 Git 的源码和锁文件安装的依赖。

友链作为独立 Markdown 页面无需发布日期；内容检查仍核对标题、唯一 slug、本地图片路径和大小。头像必须与 Markdown 一起保存，构建只使用本地图片，由 Astro 生成发布资源；重建不需要访问友链站点或图片源站。

内容检查与图片预检共用 `tools/lib/content.mjs` 读取 YAML 元信息。语法错误保留为错误，并附上源 Markdown 路径、实际行号（包含开头的 `---`）和列号，便于从终端定位；标题含英文冒号加空格时需整体加引号。LF／CRLF 行号、带冒号标题和重复键由 `tools/test-content.mjs` 验证。

Bangumi 手动同步先将收藏、短评和封面保存进源码目录，前端接入时只读取已保存的内容。收藏数据库本体是按作品 ID 保存的格式化 UTF-8 JSON，可直接阅读；取得完整 Git 版本就恢复了文本库。SQL／SQLite 需要时再由记录、schema 和导出脚本离线生成。长文章直接保存为 Markdown，通过 `bgm` 引用数据库 key，正文不进入收藏库。普通构建不联网抓取，也不要求先生成 SQLite。导出的数据库文件和本机缓存不能成为唯一的数据来源。同步规则见 [架构说明](architecture.md)。

收藏库已有 781 条正式记录及 781 张缩略图。日常只保存 JSON 与图片，不保留 SQL／SQLite 数据库文件，也不自动生成它们。`make bangumi-check` 校验 JSON；`make bangumi-test` 检查两种同步模式、空值、原始换行、文本及关联还原，临时数据库在测试结束后清理。这些命令仅依赖 Python 标准库，不依赖 Astro、Node.js 包或 Bangumi 网络。首次验收时曾在独立目录中仅复制文本库、缩略图、schema 和工具后运行 46 项测试及导出，SQL 与当时工作区逐字节一致；随后按作者要求删除工作区导出物。该历史结果与范围见 [首次导入验收](bangumi-import-audit.md)。按需导出能力仍保留，但必须明确提供 `tools/bangumi.py export --output-dir <目录>`，没有默认输出目录。

手动补入新 key 使用 `make bangumi-new`，比较并更新全部当前已完成收藏使用 `make bangumi-update`，需要联网和个人 Token，与离线重建分开。认证、API／网页合并、分页及图片下载代码都在 `tools/bangumi_*.py`，只使用 Python 标准库。断点分别在 `.work/bangumi-new/` 和 `.work/bangumi-update/`；若发现私密记录，临时保管到 `.local/bangumi/`，不纳入 Git 或前端，`make clean` 保留它，长期私有备份另行处理。详见 [Bangumi 本地数据](../README.md#bangumi-本地数据)。

## 环境与网络边界

本地音频引用由 `site/lib/audio-references.mjs` 解析，渲染器源码纳入内容缓存摘要。音频集成通过 Astro 的 `addWatchFile` 监听渲染器及集成本身，`astro.config.mjs` 按源码摘要加载这两个模块，避开开发服务器原生 ESM 导入缓存；修改后重新加载 Markdown 处理器并重新编译内容缓存，避免新版播放器脚本配上旧版 HTML 而退回原生控件。客户端遇到不完整的旧控件时保留原生播放，不影响其他播放器。`site/lib/audio-integration.mjs` 为开发预览提供音频及分段请求，构建末尾从 `data/audio/` 复制原文件到 `dist/audio/`；生成网站无需源目录或音乐平台服务即可播放。音频源文件、插件、组件和 About 引用均须随源码保存。`make check` 覆盖文件名解析、路径与缺失文件、代码示例不转换、渲染器监听及分段读取，`make build` 检查 audio 的本地资源链接；音频不适用图片的 3 MB 限制，不进行转码。

连续多行 `[[audio:…]]` 属于同一段落时生成一个播放列表，空行继续分隔独立播放器；解析和校验共用 `audio-references.mjs`，逐首检查本地资源，所有引用继续从摘要与字数统计中排除。播放状态由 `site/lib/audio-playback.ts` 管理，`site/components/AudioPlayers.astro` 负责点选列表与控件，不增加依赖或外部服务。关闭 JavaScript 时每首音频保留独立原生控件。`tools/test-audio.mjs` 覆盖顺序、路径、转义、连续播放、首尾及循环、暂停与停止、静音保留、过期加载错误和多个播放器互斥；`tools/fixtures/posts/audio-playlist/` 仅在 `make smoke` 中加载，用现有音频核对静态资源，正式构建不发布样例。

Markdown 的 `[[bangumi:ID]]` 由 `site/lib/bangumi-references.mjs` 在编译时读取本地收藏与图片，样式在 `site/styles/bangumi.css`；不请求远端封面。`site/lib/bangumi-loader.mjs` 将所引用 JSON 和卡片渲染器源码纳入内容缓存摘要，开发预览同时监听 JSON 的变化。修改资料或卡片输出后，即使 Markdown 未改动也会重新编译；无需手动清缓存。引用、渲染器、加载器和收藏库必须作为完整源码保存，避免沿用旧卡片。卡片保留名称链接，不在正文显示 Bangumi 编号，`make smoke` 同时检查这一输出规则。

角色 `[[bangumi:character:ID]]` 和人物 `[[bangumi:person:ID]]` 也遵循相同规则；其 JSON 分别位于 `data/bangumi/characters/` 和 `persons/`，本地图片位于同一文本库的 `thumbnails/`，以类型前缀避免同号覆盖。格式由 `schemas/bangumi/entity.schema.json` 定义，`tools/bangumi_entities.py` 负责校验和目录导入时的资料／图片同步，也提供 `npm run bangumi:entity -- character:ID`／`person:ID` 独立下载入口。独立 key 不要求来源目录，`catalog_ids` 可为空；命令只修改文本库、图片与导入清单，不修改 Markdown。显式 SQL 导出保留角色／人物全字段，日常只保存 JSON 和图片。

目录引用的库外作品同样保存可重建资料，位于 `data/bangumi/subjects/<id>.json`；封面为 `thumbnails/subject-<id>.*`。这些记录复用引用资料 schema，类型为 `subject`，另有必须的 `subject_type`，没有收藏字段。`[[bangumi:ID]]` 优先读取真实收藏、其次读取独立资料；缓存摘要和预览监听都包含两种路径。校验与显式 SQL 导出包含此类 JSON，收藏统计及日常收藏 key 扫描不包含它们。自动同步与单独的 `bangumi:entity -- subject:ID` 都在联网阶段下载图片，构建不访问源站。

目录评语由作者维护在该文章 Markdown；API 未返回人物时允许先保存作品草稿，再独立下载人物并补写引用和评语，缺项记录不会触发构建联网补抓。导入时用过的 `.work/bangumi-catalog/<id>/page.html` 或一次性截图补录不属于重建输入；不能遗漏正式文章、角色 JSON 或缩略图而只保留临时补录。Bangumi 认证命令自动读取 `BGM_API_KEY`，详见 [Bangumi 认证](../README.md#bangumi-认证)。换机重建不需要认证。

目录通过 `npm run catalog:sync -- URL或编号` 显式指定，由 `tools/bangumi_catalog.py` 联网导入成普通 Markdown 草稿；重新导入有差异时先保存候选，保护作者手动补入的人物。构建、换机重建均不需要重新运行导入。`npm run catalog:test` 校验目录编号与 URL 输入、引用解析、作品分页、人物缺项时生成草稿、独立 key 下载及不覆盖手写内容；`make smoke` 从 `tools/fixtures/posts/bangumi-catalog/` 加载目录样例，正式构建排除测试样例。使用方式见 [条目引用与 Markdown 目录](bangumi-catalogs.md)。

长文章的 Markdown、同目录图片、固定日期及作品关联随源码保存，作者直接编辑这些文件。已有 `source.kind: bangumi-blog` 来源元信息仍由 `site/content.config.ts` 校验；构建使用本地内容，不抓取原站正文或图片。

目前 `make setup` 支持 macOS 13.5 及以上的 Intel 和 Apple Silicon，不需要 Homebrew 或 sudo。GitHub Actions 使用 `macos-15`，复用同一安装与构建入口；本轮不引入 Linux、Windows 的自动安装支持。

首次安装工具和依赖允许联网。工具版本与直接依赖固定，完整依赖由 `package-lock.json` 锁定；更新依赖时必须同时保存配置和锁文件。维护规则见 [依赖维护](dependencies.md)。

安装完成后，普通构建使用仓库内的源内容和本地依赖，不请求 Bangumi 或日期服务，也不需要发布凭证。原文中的外链和第三方播放器仍由相应网站提供，但不影响静态网页生成。日期栏使用随源码保存的 [Eora 日期规则](eora-calendar.md)，在浏览器本地更新。

文章评论由 `site/components/GiscusComments.astro` 保存完整的嵌入配置和容器样式，`site/pages/post/[slug].astro` 在文章下方引用。开发预览、静态预览与正式构建共用此组件；构建不下载 giscus 脚本、不请求 GitHub，也不需要评论服务 Token。浏览器访问时加载 `https://giscus.app/client.js`，评论 iframe 懒加载；此交互依赖 giscus 和 GitHub 的在线服务，评论数据由发布仓库的 Discussions 保存，源码重建恢复的是接入配置。评论按 `pathname` 严格匹配，相同文章路径的本地预览与线上页面使用同一个讨论；更换文章标题不会改变关联，修改 slug 会改变关联路径。

RSS 由 `site/pages/rss.xml.ts` 离线读取文章集合，生成静态 `dist/rss.xml`，与网站一同部署。标题和摘要复用现有 Markdown 解析逻辑，发布日期保留源文档对应的时刻；无新增依赖、客户端脚本或外部订阅服务。全站页脚及头部自动发现链接由 `site/layouts/Base.astro` 保存。正式构建与草稿预览均排除草稿、`unlisted` 文章及 Bangumi 短评。`make smoke`、`make build` 的产物检查会解析 XML，按 Markdown 核对收录范围、日期排序、绝对链接、稳定标识及页面订阅入口。

以下目录是可重建的运行时、依赖或产物，不提交到源码仓库：`.tools/`、`.venv/`、`.cache/`、`node_modules/`、`.astro/`、`.work/`、`dist/`。凭证使用本地环境变量或发布平台的 Secrets，不写入公开仓库。

Actions 仅持久化 `.cache/astro/assets/` 中的图片转换结果，不保存内容快照、`dist/` 或 `node_modules/`。任务启动后将 `.cache/astro-preview/assets` 链接到 `../astro/assets`，让 `make smoke` 与 `make build` 共用转换结果；两个模式的内容缓存和输出目录仍独立，本地日常构建的目录配置不变。缓存按运行平台、处理器、Node.js 版本文件、依赖锁文件和 Astro 配置隔离，再按源码提交保存；新提交先恢复相同环境最近的缓存，由 Astro 按源图片与转换参数判断是否复用。缓存缺失或恢复失败时仍从源码完整生成，不能把缓存当作重建前提。具体恢复与保存步骤见 [发布说明](deploy.md#图片缓存)。

清理工作区使用 `make clean`；`make clean DRY_RUN=1` 只列出清单。命令移除构建产物、下载临时副本、同步候选、日志、闲置缓存、系统／Python 临时文件和根目录空的 `library-read-*` 目录，保留已安装的运行环境和依赖。同步与候选合并应先完成，清理时不要同时运行构建、安装或同步。

`tools/clean.py` 根据 Astro 的预览记录与进程状态保留运行中预览的缓存；无法确认状态时也保留。静态预览同时保留 `dist/` 和 `.work/preview-dist/`，停止预览后再次运行可清理剩余产物。清理不跟随目录符号链接；离线删除边界、预览保护和只列清单的验证由 `tools/test-clean.py` 覆盖，并纳入 `make smoke`。文档、测试样例和素材源文件虽不直接发布，也是需要保存在 Git 中的项目文件。

关于页字数统计由 `site/lib/writing-stats.mjs` 与 `site/components/WritingStats.astro` 离线读取当前文章和短评集合，输出在 `SOY YO` 图片之后、页脚之前。正式构建和草稿预览都只计已发布文章正文及收藏短评，不计自动卡片文字；汉字按字、英文按词，基准采用开发者提及的一代 70 万英文词量级，来源链接与常量随源码保存。卡片读取本地 `129094` 条目及封面，无新增依赖、外部查询或持久统计文件；内容变化后重新计算，线上随构建和部署更新。`make check` 覆盖混合语言、Markdown／HTML 排除规则、草稿与样例过滤，以及文章／短评变更后的重算。

## 在另一台 Mac 重建

前提是需要还原的源码版本已经提交并推送。选择一个新的父目录，在系统 Terminal 中执行：

```sh
git clone https://github.com/Seirandrich/blog-source.git
cd blog-source
make setup
make deps
make build
make serve
```

`make deps` 在存在锁文件时使用 `npm ci`；`make build` 先压缩超限的文章配图，再执行内容与类型检查，生成 `dist/` 并检查资源完整性及发布目录。`site/public/.nojekyll` 随源码保存并进入正式产物。`make serve` 用于查看这次正式构建，浏览器地址以终端输出为准，按 Ctrl-C 停止。

批量转正式的入口为 `npm run drafts:publish`，脚本是 `tools/publish-drafts.mjs`，复用已锁定的 `yaml` 依赖。它只修改源码中的 `draft` 布尔值，普通构建不会替作者执行此步骤；`-- --dry-run` 可查看清单。范围是文章和关于页，测试样例与 `.work/` 候选保持草稿。`make check` 包含批量操作的字段保留、预览不写入、重复执行及错误元信息检查。

日常写作使用 `make preview`，包含草稿并支持修改预览。正式构建会过滤 `draft: true`。首次换机或修改构建链路后，再运行 `make smoke` 检查含草稿的 Markdown、图片和依赖兼容性。

首页分页由 `site/lib/post-pagination.mjs` 和 `site/components/PostListPage.astro` 共用排序与展示逻辑；`site/pages/index.astro` 生成第一页，`site/pages/page/[page].astro` 生成后续静态页面，每页最多 20 篇。构建不生成重复的 `/page/1/` 或末尾空白页，不需要浏览器脚本取数。`make check` 覆盖空列表、20／21／40／41 篇边界、置顶／隐藏规则、同时间排序和首尾翻页链接；产物检查依据 Markdown 核对每页文章的顺序和数量、完整覆盖、草稿过滤、页码及前后页链接。

`make preview`（即 `npm run dev`）先运行 `BLOG_PREVIEW_SYNC=1 astro sync --force`：清除旧内容缓存，由 `site/lib/bangumi-reviews-loader.mjs` 全量读取 `data/bangumi/<id>.json`，校验后重建包含全部公开已完成收藏的页面集合；成功后才运行 `astro dev` 启动或复用开发服务器。`BLOG_PREVIEW_SYNC` 只作用于这一步同步，将缓存目录设为 `.astro/`，更新开发服务器实际读取并监听的内容快照；普通同步的 `.cache/astro/` 快照不能刷新已运行的开发服务器。因此即使 Astro 复用已有预览进程，也能加载这次全量读取的结果，无需结束原进程。随后 `/reviews/` 按请求渲染全部收藏，页眉引用最新一条有评语的记录。该命令仍是开发预览，不写正式 `dist/`。修改、新增或移除本地收藏 JSON，以及修改本地缩略图，会触发全量刷新。无评语收藏也生成条目，已有评分照常显示；未评分、未写评语或没有标签的字段留空，不添加占位文案。`subjects/`、`characters/`、`persons/` 独立资料不进入收藏列表；不抓取 Bangumi，不生成 SQL／SQLite，不修改源 JSON。

`make build` 与 `make smoke` 使用相同加载器，生成包含全部短评正文和本地封面的静态页面。分类、搜索及每页 20 条分页只在浏览器内运行，关闭 JavaScript 仍可阅读全部短评。日期使用收藏网页日期，保留原始短评换行；页眉按同一日期从有评语的记录中选择最近一条。启动时数据无效会报错，运行中的刷新失败会打印错误并保留上次有效内容。`make check` 覆盖重新启动时读取修改、增删记录、清空评分或评语后保留条目、从空字段补写评价、排除独立资料、出错后保留有效快照；输出检查核对全部收藏、短评正文、缺失字段留空、排序、封面资源和页眉链接。

每台机器独立建立运行环境，不在机器之间复用 `.venv/` 或 `node_modules/`。移动工作目录后，按 README 重新建立本地环境，避免沿用含旧路径的虚拟环境。

短评标签由 `site/lib/review-filters.mjs` 从同一份收藏集合实时派生，`site/pages/reviews.astro` 生成全部标签、数量和每条收藏的标签数据；无独立标签文件或外部请求。预览的 JSON 监听刷新同时更新列表和标签，构建从最新集合重新计算。浏览器将分类、关键词和全部勾选的完整标签取交集，标签选项与数量基于完整筛选结果（含全部已选标签、跨所有分页）统计，数量为 0 的选项隐藏，取消标签后重新扩展；页码和多个标签选择通过重复的 `tag` 查询参数保存在 URL，原单标签链接也可恢复。`tools/test-bangumi-reviews.mjs` 验证重复标签去重、无评语收藏、多标签交集、逐步收窄与取消后的标签计数，以及 JSON 标签修改、收藏增删和重新加载后的数量；构建产物检查逐项对照本地 JSON 的标签与计数。

## 验收与保存状态

涉及构建链路、依赖或源码完整性的修改，应在独立目录中验证：只使用该版本可纳入 Git 的源码，重新按锁文件安装依赖并构建。已经提交的版本优先用全新克隆验证；未提交的候选变更可用独立源码副本验证，但这只证明候选内容完整，不能证明远端已保存。

验收覆盖：

1. 不读取仓库外的工作目录、发布仓库或本机独有素材；不复制旧 `dist/`、`node_modules/` 代替安装和构建。
2. `make smoke`、`make build` 成功；正文、图片、附件、CSS 和字体引用完整，图片满足大小限制。
3. 以当前 Markdown 为准核对文章固定网址、草稿与隐藏文章的可见性；输出中不能缺少应发布的文章，也不能残留源码中已删除的文章。
4. 生成的 `dist/` 可以作为完整静态站点独立托管；今日日期按访问时刻变化。

修改图片缓存流程时，还应在无缓存的独立源码副本中执行工作流的图片缓存准备步骤，再运行 `make smoke`、`make build`，确认正式构建复用草稿构建产生的图片，且不发布测试样例。随后仅保留／恢复 `assets/` 图片缓存，清除内容缓存与输出后重建，检查图片日志的复用情况及输出完整性；修改源图片或转换参数后，应只重新生成受影响的副本。依赖仍必须从锁文件安装，不能复制旧 `node_modules/`。

一次修改的保存与发布状态需要明确区分：

| 状态 | 能说明什么 |
| --- | --- |
| 工作区修改并构建通过 | 本机现有文件可以生成网站 |
| 已提交 | 该源码版本已记录在本地 Git 历史中 |
| 已推送 | 另一台机器可以从远端取得这个版本 |
| 已发布 | 对应构建产物已经更新到线上网站 |

交付时应检查 `git status --short`，将需要的新增、修改、删除文件作为完整变更纳入同一次或相互依赖的提交。只改生成文件、遗漏未跟踪图片，或只在本机保存配置，都不算完成源码交付。

## 两个仓库的发布约定

源码和发布仓库均公开。日常维护 `blog-source` 的 `main`；`Seirandrich.github.io` 的 `gh-pages` 接收编译产物。工作流 `.github/workflows/deploy.yml` 与 `tools/deploy.py` 已保存；远端首次启用还需配置密钥、推送完整源码并切换 Pages 来源，步骤见 [发布说明](deploy.md)。本地验证不能替代云端首次构建和线上验收。

源码推送触发 macOS 上的 `make setup`、`make deps`、`make bangumi-check`、`make deploy-test`、`make image`、`make smoke`、`make build`，成功后才将 `dist/` 连同 `.nojekyll` 发布到目标分支；Pull Request 只构建检查。构建失败保留现有线上版本。发布提交记录源码提交编号，发布前再次核对远端 `main`，拒绝旧源码覆盖新发布；并发冲突使用普通 Git 推送报错，不强制覆盖。现有 `master` 保留。

跨仓库使用仅授权发布仓库的可写 Deploy Key，私钥存放在源码仓库的 Actions Secret `PAGES_DEPLOY_KEY`。部署凭证只参与发布，不参与本地构建；SSH 主机公钥在 `config/github-known-hosts` 中固定。发布仓库中的生成文件由源码重建；修复和回退从源码版本开始，用 `git revert` 形成新的源码提交，再构建发布。

`make deploy-test` 使用临时本地 Git 仓库离线验证首次发布、旧资源移除、提交历史保留、无变化、过期任务、并发冲突与无效产物保护。修改发布链路时，与 `make check`、`make smoke`、`make build` 及独立源码重建一并执行。
