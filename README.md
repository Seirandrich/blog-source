# blog-source

博客源码仓库，支持 Typora 相对图片、公式、目录、封面和归档。首页每页显示 20 篇文章，每页首篇展示最多 500 字符的摘要，其余文章列出标题、日期、标签和已有头图。单张源码图片及发布图片上限为 3 MB。Bangumi 已完成收藏及缩略图已保存为本地文本库；短评页与页眉最近短评直接读取本地数据，预览启动时全量重建。跨仓库发布工作流已保存，首次启用按 [GitHub Pages 发布说明](docs/deploy.md) 配置。

本仓库保存还原博客前端所需的完整源码与素材。克隆已提交版本后，依次运行 `make setup`、`make deps`、`make build` 即可重建 `dist/`；正常构建只读取本仓库与已安装的依赖。项目规则见 [AGENTS.md](AGENTS.md)，换电脑的完整步骤、平台范围及验收标准见 [前端重建与交付规范](docs/rebuild.md)。

GitHub Actions 会保存图片转换缓存，后续构建复用已有结果；同一次任务中的草稿测试与正式构建共用图片缓存，内容缓存各自独立。缓存命中时日志显示 `reused cache entry`；新增或修改的图片、尺寸／质量等转换参数变化时重新生成对应副本。首次运行、缓存被清理或工具／配置版本变化时会重新处理图片，始终保留源码原图。缓存策略见 [发布说明](docs/deploy.md#图片缓存)。

## 本地环境：无需 Homebrew

支持 macOS 13.5 及以上的 Intel 和 Apple Silicon。安装官方预编译的 Node.js，以及 Astral 发布的 uv；由固定版本的 uv 安装独立 Python。全部安装到当前项目目录，无需 sudo，不修改系统 Python 或 shell 配置。

| 工具 | 固定版本 | 用途 |
| --- | --- | --- |
| Node.js | 24.24.0 LTS | 后续运行 Astro、构建静态网站 |
| npm | 随 Node.js 安装包提供 | 安装网站依赖 |
| uv | 0.13.14 | 下载、管理独立 Python |
| Python | 3.13.18 | Bangumi 同步、校验与发布 |
| Astro | 7.5.1 | 静态网页生成器 |

版本分别保存在 `.node-version`、`.uv-version`、`.python-version`。Node.js、uv 的下载包在解压及运行前使用 `tools/checksums.txt` 中的 SHA-256 校验；Python 下载信息和校验值由固定版本的 uv 提供。

首次在另一台 Mac 使用时，在系统 Terminal 中执行：

```sh
git clone https://github.com/Seirandrich/blog-source.git
cd blog-source
make setup
```

已经有本地仓库时，进入仓库后直接运行 `make setup`。成功后会自动检查 Node.js/npm、Python 的 SSL 和 SQLite 模块。重复运行会复用已经安装的匹配版本；下载失败后也可以重新运行。只在最终显示“环境检查通过”时视为安装完成。

安装后的常用命令：

```sh
make doctor
make shell
# 现在可以直接运行 node、npm、python、uv
node --version
python --version
exit
```

也可以不进入子终端，直接执行：

```sh
bash tools/env.sh run node --version
bash tools/env.sh run python --version
```

`make shell` 仅为当前项目临时设置 PATH；退出后恢复原终端环境。首次安装需要访问 `nodejs.org`、GitHub 及其下载域名；后续安装 Astro 依赖需要访问 `registry.npmjs.org`。

## 安装网站依赖和本地预览

```sh
make deps
make build
make smoke
make preview
```

浏览器打开终端提示的地址，默认是 <http://127.0.0.1:4321/>。修改 Markdown 后预览自动更新，按 Ctrl-C 停止。

每次 `make preview` 执行时，自动重新读取 `data/bangumi/` 根目录的全部收藏 JSON，重建全部收藏条目（含未写短评的收藏）及页眉最近短评；终端显示收藏与短评数量。命令先运行 `BLOG_PREVIEW_SYNC=1 astro sync --force`，将全量读取结果写入开发服务器使用的内容缓存，再启动或复用开发服务器；已有预览也会加载新结果，无需结束原进程。打开 `/reviews/` 即可查看本地封面、评分、收藏日期与完整短评，支持分类、搜索和每页 20 条的分页。没有评语的收藏也生成条目，评分、评语、标签缺失时留空，已有值照常显示；数量分别统计收藏和有正文的短评。页眉最近短评只从有评语的记录中选取。预览期间修改、新增或移除本地记录会自动刷新；不需要手动清缓存或另跑生成命令。此过程只读本地文件，更新 Bangumi 来源数据仍使用 `make bangumi-new`／`make bangumi-update`。

短评页右侧的标签栏直接从上述收藏 JSON 汇总，按每个标签对应的收藏条目数量降序排列，同一条收藏的重复标签只计一次，也包含没有评语的收藏。标签支持复选，只显示同时包含全部所选标签的收藏；可单独取消勾选，或选择“全部标签”清空。所选标签与分类、作品名／短评搜索取交集，每次修改条件回到第一页，多个标签通过重复的 `tag` 查询参数与页码一起保存在 URL。标签选项与数量按当前分类、作品搜索和全部已选标签的交集统计，覆盖所有匹配条目而非仅当前页；数量为 0 的标签隐藏，取消勾选后恢复相应选项。没有匹配条目时可用“全部标签”清空选择。“查找标签”只缩小当前可用标签的选项范围，并保留其中已选的标签。桌面标签栏可独立滚动，手机上默认收起为列表上方的展开栏，展开后可连续勾选。新增、修改或移除本地收藏 JSON 时，预览中的标签名称与数量跟列表一起刷新；正式构建也按最新 JSON 重算，不维护额外标签库、不请求 Bangumi。

开发服务器会忽略工具、Python 环境和缓存目录，避免监听大量与写作无关的文件。

| 命令 | 行为 |
| --- | --- |
| `make deps` | 首次安装并生成 `package-lock.json`；之后用 `npm ci` 按锁文件安装 |
| `make preview` | 启动时全量重建本地短评，显示草稿并监听内容修改 |
| `make check` | 检查源图片的 3 MB 上限、路径、唯一网址、Eora 日期边界，以及 Astro 和 TypeScript |
| `make smoke` | 验证 SVG 依赖兼容性，并把含草稿的网站构建到 `.work/preview-dist/`，检查 Markdown、图片和资源 |
| `make build` | 先原位压缩 `content/posts/` 中超过 3 MB 的图片，再检查内容、过滤草稿并构建到 `dist/` |
| `make deploy-test` | 用临时本地 Git 仓库验证发布、旧文件清理和并发保护，不联网、不更新网站 |
| `make serve` | 预览已构建的正式网站 |
| `make audit` | 保存带时间和锁文件摘要的审计报告；有漏洞或查询失败时返回非零状态 |
| `make image` | 递归扫描 `content/posts/`，将超过 3 MB 的图片压缩后原位替换，保留文件名和格式 |
| `make image INPUT="原图路径" OUTPUT="输出路径（不带扩展名）"` | 创建不超过 3 MB 的图片副本，保留原图，不覆盖已有输出 |
| `make clean` | 一键清理临时文件和缓存；自动保留运行中的预览所需文件，以及源码、Git、运行环境和依赖 |
| `make clean DRY_RUN=1` | 只列出清理清单，不删除文件 |

`package.json` 固定直接依赖版本，首次安装生成的 `package-lock.json` 也应提交 Git。普通构建和检查不拉取 Bangumi 数据。

如果安装输出漏洞数量，先运行 `make audit` 取得具体依赖、影响范围和修复版本。不要直接运行 `npm audit fix --force`；它可能跳过现有版本约束并引入不兼容升级。

当前为修复 css-what 公告而设置了精确版本覆盖，并明确跳过 fsevents 的安装脚本，使用包内的 macOS 预编译模块。原因、兼容性检查与维护方式见[依赖维护](docs/dependencies.md)。

## Markdown 音频播放器

音频放在 `data/audio/`（可含子目录），在 Markdown 中独立一段写一行即可：

```md
[[audio:文件名.mp3]]

[[audio:文件名.mp3|显示的歌名]]
```

路径以 `data/audio/` 为基准，也接受 `[[audio:/data/audio/文件名.mp3]]`；中文、空格和下划线直接写，无需 URL 编码。未指定歌名时使用去掉扩展名的文件名。支持 MP3、M4A、OGG、Opus、WAV、FLAC、AAC，实际能否解码取决于浏览器。代码块与行内代码中的示例保持原样。

连续写多行、**中间不留空行**，就组成一个按书写顺序播放的列表：

```md
[[audio:Creedence_-_Fortunate_Son_ost_black_ops_(mp3.pm).mp3|Fortunate Son — Creedence Clearwater Revival]]
[[audio:invisible-duranduran.mp3|INVISIBLE — Duran Duran]]
```

用空行隔开则仍是多个独立播放器；每行只写一个引用，列表与正文之间留空行。所有曲目都检查本地文件是否存在、路径与大小写，后面的歌曲缺失也会报告错误。整个列表不进入文章摘要、RSS 摘要或字数统计。

About 和文章使用同一个 iDroid 磁带菜单播放器：顶部深色横条显示 `SELECTED CASSETTE TAPE`，下方透明背景单行显示当前 `曲名 — 艺术家`，再往下为进度条、时间和底部图标按键。标题过长时可在该行横向滚动。多曲目时点击深色横条展开列表，显示当前序号／总数；点选歌曲直接播放，列表随后收起。可用 Tab、回车／空格选择，列表内也支持上下方向键、Home／End 和 Esc。

| 操作 | 单曲 | 多曲目列表 |
| --- | --- | --- |
| 左右双箭头 | 后退／前进 10 秒 | 上一首／下一首，保持当前播放或暂停状态 |
| 一首结束 | 停止 | 自动接下一首，最后一首结束后停止 |
| 循环按钮 | 单曲循环 | 列表循环，最后一首接回第一首 |
| 停止按钮 | 当前曲目归零 | 当前曲目归零，保留选中的歌曲 |

播放键只在按下时显示底色，松开恢复透明。静音在切歌后保留；同页播放另一个播放器会暂停前一个。点击播放或点选曲目后才加载音频，不自动预加载整个列表。某首播放失败时可重试或手动选择其他歌曲；禁用 JavaScript 时每首保留自己的原生控件。图标与样式保存在源码中，无需新依赖或音乐平台接口。

`make preview` 直接提供本地音频，`make build` 将 `data/audio/` 中的音频原样复制到 `dist/audio/`，与网站一起发布；音频源文件须随源码提交。`make check` 检查引用是否存在、大小写和路径，正式构建也校验音频链接；播放器引用不进入首页／RSS 摘要或字数统计。

## 关于页字数统计

关于页 `SOY YO` 图片下面自动汇总已发布文章正文与本地 Bangumi 短评：中文按汉字、英文按完整单词计数，英文缩写和连字符复合词各算一词。包括已发布的 `unlisted` 文章；草稿、测试样例、关于／友链正文、元信息、代码、公式、图片说明、网址、HTML 注释和 Bangumi 自动卡片资料不计入，目录中作者自己的评语照常计入。只统计本地 JSON 的短评正文，不计作品介绍、标签或评分；每条短评只计一次。

统计在每次预览请求和构建时从当前内容集合重新计算，文章或本地收藏更新后自动变化，无需额外命令。线上数字随重新构建、部署更新；访问时不抓取文章或 Bangumi。显示采用“汉字数＋英文词数”，除以 700,000 与《Pillars of Eternity》一代作近似趣味比较，不作中英文翻译长度换算。基准来自 [Brandon Adler 于 2015-02-18 的开发者回复](https://forums.obsidian.net/topic/69340-we-no-longer-have-the-portuguese-language/?comment=1571349&do=findComment)：发行前需翻译文本已超过 70 万词，不是含 DLC 最终版的精确计数。点击页面中的倍数可查看来源；下方卡片读取本地 `129094` 条目与封面。

## RSS 订阅

全站页脚的 **RSS** 链接指向 [https://seirandrich.github.io/rss.xml](https://seirandrich.github.io/rss.xml)，将这个地址粘贴到 RSS 阅读器即可订阅。页面头部也提供订阅源自动发现链接。

`site/pages/rss.xml.ts` 在 `make build` 时生成静态 `dist/rss.xml`，随网站一起发布，无需额外命令、依赖或后台服务。订阅包含全部正式且非 `unlisted` 文章的标题、原始发布日期、最多 500 字符的摘要、标签及原文链接，按日期倒序排列，置顶不影响顺序；不包含 Bangumi 短评。草稿在本地预览和烟雾测试的 RSS 中也始终排除。后续发布文章并重新构建、部署后，阅读器便可获取更新。

## 文章评论（giscus）

每篇文章详情页 `/post/<slug>/` 的正文下方自动显示 giscus 评论区。`make preview`、`make serve` 和 `make build` 共用文章模板；GitHub Actions 的构建也会包含评论区，无需新增命令或逐篇修改 Markdown。首页列表、短评、归档、关于和友链页不加载评论组件。

配置保存在 [GiscusComments.astro](site/components/GiscusComments.astro)，连接 `Seirandrich/Seirandrich.github.io` 的 `Announcements` 分类，使用 `gruvbox_dark` 深色主题（米黄色文字、暖灰底色和灰绿色链接），保留中文、回应、底部输入框和评论 iframe 懒加载。以后更换内置主题只需修改此组件的 `data-theme`，预览与构建会自动使用新配置。仓库需保持公开、启用 Discussions，并给 giscus App 授权；仓库与分类 ID 是公开配置，不需要在构建环境提供 Token。

评论按文章 `pathname` 严格匹配，例如 `/post/example/`。本地与线上相同路径会使用同一个公开讨论，在本地发表评论也会写入该讨论。修改标题不影响关联；修改文章 `slug` 会改变评论路径。首次有人留言或回应时由 giscus 创建讨论，无需提前为每篇文章建帖。

构建只输出评论组件，不请求 giscus 或 GitHub，也不抓取评论快照。浏览器打开文章后从 giscus 加载评论，阅读和留言需要能访问相应服务；评论数据保存在 GitHub Discussions，重建网站不会清空它们。

## 更新线上网站

日常编辑并预览后，将完整源码提交、推送到 `blog-source/main`。`.github/workflows/deploy.yml` 在 macOS 上安装固定工具与依赖，完成检查和正式构建后，把 `dist/` 的内容发布到 `Seirandrich.github.io` 的 `gh-pages` 分支，再由 GitHub Pages 上线。

首次启用需要配置 `PAGES_DEPLOY_KEY`，推送完整源码，并在首次生成 `gh-pages` 后将发布仓库的 Pages 来源设为 `gh-pages` 的根目录；现有 `master` 保留。具体命令与设置位置见 [发布说明](docs/deploy.md)。

`make build` 仍只做本地构建，`npm run drafts:publish` 仍只修改草稿标记。检查失败不上传，旧任务会核对最新源码版本，产物未变化不新增发布提交。也可在源码仓库 Actions 中选择 **Build and deploy blog → Run workflow → main** 手动重试。

## npm 命令完整用法

本节覆盖 `package.json` 中全部 npm 脚本。命令在项目根目录执行，首次使用先完成 `make setup` 和 `make deps`。

### 运行环境与参数

先运行 `make shell`，即可直接使用下文的 `npm` 命令；完成后输入 `exit` 退出项目命令环境。如果仍在普通系统 Terminal 中，在命令前加 `bash tools/env.sh run`，例如：

```sh
bash tools/env.sh run npm run drafts:publish -- --dry-run
```

`npm run 名称 -- 参数` 中的 `--` 用于把后面的参数传给脚本。标题含空格时用引号包住。本文的命令示例分别展示不同操作，按需要执行。

| npm 基础命令 | 用途 |
| --- | --- |
| `npm run` | 列出本项目可用的全部脚本 |
| `npm ci` | 按现有锁文件重新安装依赖；日常可直接用 `make deps` |
| `npm install` | 安装依赖；新增或更新依赖时按 [依赖维护](docs/dependencies.md) 同步保存清单与锁文件 |
| `npm audit` | 联网查询依赖漏洞；需要留存项目审计报告时用 `make audit` |

### 全部项目脚本

| 命令 | 用途与结果 |
| --- | --- |
| `npm run dev` | 启动时全量重建本地短评，显示草稿，编辑内容后自动更新；对应 `make preview` |
| `npm run check` | 检查内容、图片和关联，运行日历、条目引用、短评重建、文章分页与批量转正式测试，再执行 Astro／TypeScript 检查 |
| `npm run build` | 先执行 `check`，再生成静态网站；默认排除草稿并输出到 `dist/` |
| `npm run preview` | 本地查看已构建的网站，默认读取 `dist/`；先构建，再启动，文件不会随源码修改自动重建 |
| `npm run drafts:publish` | 将全部文稿的显式 `draft: true` 改为 `false`，列出修改文件 |
| `npm run catalog:new -- "目录标题"` | 离线新建 Markdown 目录草稿，保存到 `content/posts/<slug>/index.md` |
| `npm run catalog:sync -- 66789` | 按目录编号或 Bangumi 目录 URL 同步；首次生成草稿，再次同步生成候选差异 |
| `npm run bangumi:entity -- 409344 character:40182` | 下载作品、角色或人物资料及缩略图，打印 Markdown 引用。纯数字表示作品 |
| `npm run catalog:test` | 离线运行条目引用、目录导入、网页补齐和资料下载测试，使用测试数据，不请求个人 Token |

`npm run dev` 是日常写作预览，`npm run preview` 是构建成品预览；`make preview` 对应前者，`make serve` 对应后者。两种服务器默认监听 `127.0.0.1:4321`，以终端显示的地址为准，按 Ctrl-C 停止。可通过参数换端口：

```sh
npm run dev -- --port 4322
```

正式交付时使用 `make build`。它会先调用 `make image`，再以正式模式运行 `npm run build`，最后检查生成页面及资源。构建不拉取 Bangumi，也不自动提交 Git 或部署网站。

### 草稿批量转正式

只查看将修改哪些文稿：

```sh
npm run drafts:publish -- --dry-run
```

实际将全部草稿标记为正式：

```sh
npm run drafts:publish
```

范围为 `content/posts/**/index.md` 和 `content/about/index.md`。只改顶层 `draft` 布尔值，保留正文、注释、日期、标签和 `unlisted`；已正式文稿不重写。测试样例与 `.work/` 同步候选不参与，重复执行没有额外修改。随后用 `make build` 生成正式网页，再走 Git 提交、推送和部署流程。

### Bangumi 认证

收藏同步（`make bangumi-new`、`make bangumi-update`）、账号验证（`make bangumi-auth-test`）、目录同步（`npm run catalog:sync`）和资料下载（`npm run bangumi:entity`）共用个人 Access Token。

命令优先读取环境变量 `BGM_API_KEY`，若为空则读取 `BGM_API_key`。两者都未设置或只有空白时，终端会提示输入并隐藏内容。请只提供 Token 本身，省略 `Bearer` 前缀。命令不会打印或保存 Token，也无需网页 Cookie。

可用 `make bangumi-auth-test` 验证账号并下载两张测试缩略图，正式收藏库保持不变。离线新建目录、预览和构建均不需要 Token。

### 新建与同步目录

离线新建时，`--slug` 可固定文章网址；省略时按当前时间生成。已有同名文章不会被覆盖：

```sh
npm run catalog:new -- "2026 年度作品记录" --slug annual-2026
```

从 Bangumi 导入或重新核对指定目录，传入编号或 URL：

```sh
npm run catalog:sync -- 66789
# 或使用目录链接：
npm run catalog:sync -- https://bangumi.tv/index/66789
```

支持 `bangumi.tv`、`bgm.tv`、`chii.in` 的 HTTP／HTTPS 目录链接；链接中的查询参数和页内锚点不影响目录编号。只同步指定目录，不限定年份，也不自动遍历其他目录。

`catalog:sync` 默认验证账号 `seiran`，可用 `--username` 指定其他账号。Token 与目录创建者需属于该账号。凭证读取方式见 [Bangumi 认证](#bangumi-认证)。

新导入的目录为 `draft: true`，默认 `tags: ["杂谈"]`。离线 `catalog:new` 的标签由作者填写。目录引用到本地收藏之外的作品时，会自动补下载独立资料与封面；未取得的人物或图片会提示待补，保存已经取得的内容。

已有文章原样保留；发现差异时，候选保存在 `.work/bangumi-catalog/<目录ID>/index.md`，差异在同目录的 `changes.diff`。此时单篇命令返回退出码 **2**，表示需要审阅合并，不代表原文丢失。具体边界见 [条目引用与 Markdown 目录](docs/bangumi-catalogs.md)。

### 下载作品、角色和人物

用作品数字 ID 下载独立资料和封面。

```sh
npm run bangumi:entity -- 409344
```

一次可以下载多个作品，重复 ID 自动去重。

```sh
npm run bangumi:entity -- 409344 1529 14271
```

命令使用[共用的 Bangumi 认证设置](#bangumi-认证)，默认验证账号 `seiran`，可用 `--username` 指定其他账号。作品资料通过 `GET https://api.bgm.tv/v0/subjects/<ID>` 获取，并下载 API 返回的封面图片，不解析作品网页。

| 保存内容 | 路径 |
| --- | --- |
| 作品资料（本名、中文名、类型、简介、infobox） | `data/bangumi/subjects/<ID>.json` |
| 本地封面 | `data/bangumi/thumbnails/subject-<ID>.<扩展名>` |
| 本次结果与待补项 | `data/imports/bangumi/entities-latest.json` |

下载完成后会打印 `[[bangumi:ID]]`，可直接复制进 Markdown。再次运行会更新该作品的独立资料，内容未变化不重写 JSON，同源有效封面复用；获取失败保留已有数据并记录待补。它不创建或更改个人收藏、评分、短评，不修改文章。已存在的真实收藏仍优先用于网页展示。可选 `--catalog 66789` 记录来源目录；未指定时新资料的 `catalog_ids` 为空数组。

作品也可以写成 `subject:作品编号`。角色用 `character:角色编号`，现实人物用 `person:人物编号`。一条命令可混用数字、带类型的编号和 Bangumi HTTPS 链接，只需验证一次账号。

```sh
npm run bangumi:entity -- subject:409344 character:100656
```

为资料记录来源目录，可加 `--catalog`：

```sh
npm run bangumi:entity -- character:40182 --catalog 66789
```

使用原站链接也可以：

```sh
npm run bangumi:entity -- https://bangumi.tv/character/40182
```

`--username` 默认 `seiran`。`--catalog` 只记录来源关系，不修改该目录文章。资料与缩略图保存到 `data/bangumi/` 对应子目录，记录同号的不同类型时互不覆盖；不创建评分或收藏状态。命令完成后，将它打印的 `[[bangumi:作品ID]]`、`[[bangumi:character:ID]]` 或 `[[bangumi:person:ID]]` 写入 Markdown。单项资料或图片暂不可用时保留已有数据、记录待补，之后可以重试。

收藏清单的新增／更新使用 `make bangumi-new`、`make bangumi-update`，与独立资料下载的用途不同，详见 [Bangumi 本地数据](#bangumi-本地数据)。

### 查看参数帮助

```sh
npm run drafts:publish -- --help
npm run catalog:new -- --help
npm run catalog:sync -- --help
npm run bangumi:entity -- --help
npm run dev -- --help
npm run preview -- --help
```

`npm run check`、`npm run build` 和 `npm run catalog:test` 按上表直接运行，无需额外参数。

## 内容与代码

| 路径 | 内容 |
| --- | --- |
| `content/posts/<目录>/index.md` | 文章及其元信息，图片同目录或放子目录 |
| `content/about/index.md` | 关于页，网址为 `/about/` |
| `media/shared/`、`media/branding/` | 共用占位图、网页 logo 原始素材；详见 [素材说明](media/README.md) |
| `site/` | Astro 页面、组件、内容规则和样式 |
| `tools/` | 环境安装和静态产物检查 |
| `tools/fixtures/` | 构建测试源码，仅 `make smoke` 加载，不混入日常文章 |
| `astro.config.mjs` | 源码位置、输出位置和站点 URL |

`tools/fixtures/posts/local-preview/index.md` 是构建测试草稿，使用带中文和空格文件名的同目录图片。它仅在 `make smoke` 中加载，日常预览和正式构建均不列出。你自己的文章仍可用 `draft: true` 在本地预览、从正式构建中过滤；公开源码中的草稿仍是公开内容。

一键把所有草稿标记为正式（在 `make shell` 中执行，或使用 `bash tools/env.sh run npm run drafts:publish`）：

```sh
npm run drafts:publish
```

可选 `npm run drafts:publish -- --dry-run` 只列出待修改文件。命令扫描 `content/posts/**/index.md` 和 `content/about/index.md`，只将元信息中的布尔值 `draft: true` 改为 `false`，保留正文、注释、日期、标签、`unlisted` 及其他字段；已正式或没有 `draft` 的文稿保持原样。重复执行没有额外修改，测试样例和同步候选不在范围内。发现无效元信息时，在写入前停止；每个成功修改的文件都会列出。

这一步修改的是本地源码中的发布标记。随后运行 `make build` 生成正式网站，再按 Git 提交、推送和部署流程发布到线上；命令本身不提交 Git 或访问网络。

首页按置顶优先、同组日期倒序排列，每页 20 篇。第一页为 `/`，后续页为 `/page/2/`、`/page/3/` 等，底部提供上一页、页码和下一页；不足一页时不显示分页栏。每页都是独立静态页面，刷新、直接访问、浏览器前进后退以及关闭 JavaScript 时均可使用。草稿与隐藏文章按既有规则过滤后再分页，置顶文章只在排序后的位置出现一次。

每页首篇的摘要自动取自正文，去掉图片、代码块和 HTML 标签，保留链接文字，最多 500 个可见字符。其他文章展示标题、日期、标签和已有头图；点击标题或首篇的“阅读全文”进入完整文章。

全站抬头采用单行 DuckNest、栏目导航和右侧日历三区布局，日期下方展示最近一条 Bangumi 短评，点击可直达完整正文。普通日期显示 Eora 日、瓦利亚月名和公历年份，前面用较小、稍淡的字显示完整 Eld Aedyran 星期名，窄屏时星期另起一行，不显示悬停提示。将现实的一年等比例映射到 334 天，自动处理闰年和月日、节日切换；每月五日一周、循环四周，节日不参与星期轮换，节日期间只显示节日名称，不加星期、日数或年份。全部计算在浏览器本地完成，无需日期服务或每日重新部署；日历数据和算法都随源码保存。规则与验证说明见 [Eora 日期](docs/eora-calendar.md)，整体风格见 [页面视觉约定](docs/visual-design.md)。

内容规则支持 `slug`、固定 `date`、可选 `title`、`tags`、`bgm`、`draft`、`cover`、`toc`、`unlisted` 和 `pinned`。省略 `title` 时，页面使用正文第一个一级标题。文章目录名与 URL 分离，URL 使用 `slug`。`unlisted: true` 保留直达页面，但不出现在首页或归档列表；它并不提供访问控制。`toc: true` 自动生成目录。新建文章工具和标签/作品索引页面尚待加入。

标题等 YAML 文本值包含英文冒号加空格（`: `）时，用引号包住整个值，例如 `title: "HKSpeedRun: GitS, Gunpla, et al."`。元信息语法错误会报告 Markdown 文件路径、实际行号和列号，按提示修改源文档即可；缺图回退不会忽略 YAML 语法错误。

## 图片

图片继续与 Markdown 放在一起，例如 `![说明](./photo.webp)`；中文或空格文件名可写 `![说明](<./配图 示例.png>)`。封面写为 `cover: ./cover.webp`。

引用的本地图片不存在或路径大小写不匹配时，统一显示 `media/shared/cute-carlotta-placeholder.jpg`（cutecarlotta），不再因缺图终止构建。正文、引用式图片、HTML 图片、封面、友链头像与 Bangumi 缩略图均适用。`make build`、`make preview`、`make serve`（含对应 npm 命令）会在终端输出 `[图片提示]`，列出引用文件和原图片路径。Markdown 和 JSON 不会被改写，补回原路径图片后预览自动恢复，正式网站重新构建即可恢复；`make serve` 仍预览已有 `dist/`。未设置封面的文章保持无封面。损坏文件和非法路径仍会报错。

**`make build` 会在内容检查之前自动压缩超限的文章配图，并原位替换源文件。** 范围包括 `content/posts/` 下的草稿。如果要保留高清原图，请先在文章目录外另存一份。只想压缩图片时，单独运行以下命令。

```sh
make image
```

不传 `INPUT`、`OUTPUT` 时，递归扫描 `content/posts/`（包含各文章的图片子目录），只处理严格大于 3,000,000 字节的图片。压缩完成并校验后原位替换，文件名、扩展名和 Markdown／`cover` 引用保持不变；达到上限或更小的文件不重写，重复执行不会再次压缩它们。先尝试保留分辨率，必要时降低质量或尺寸，支持 JPEG、PNG、WebP、AVIF 和 GIF，并保留 GIF／WebP 动画的帧数、时长和循环信息。无法处理的格式（如 SVG／ICO）、损坏图片或压缩失败会保留原图并报出路径，继续处理其他图片，最后返回非零状态。

自动压缩仅限 `content/posts/`。其他目录和构建产物仍须符合 3 MB 上限。单独运行 `make check`、`make smoke` 或 `npm run build` 时只检查大小，不会改写源图片。

需要保留原图并单独生成副本时，仍可指定输入、输出：

```sh
make image INPUT="/path/to/photo.png" OUTPUT="content/posts/my-post/photo"
```

工具可能保留原格式，也可能输出 WebP，因此 `OUTPUT` 不带扩展名。它先保留原分辨率，必要时逐步降低质量或尺寸，最终确保不超过 3,000,000 字节。不会覆盖输入或同名已有输出。正文配图可继续使用 PNG/JPEG；构建时 Astro 会生成网页用图。

单图副本模式下，超过上限的原图请存放在内容目录以外，或随后用裸 `make image` 处理文章目录中的原图；只要超限图片仍在受检查目录中，`make check` 就会报错。只提供 `INPUT` 或 `OUTPUT` 会报用法错误，不会触发批量替换。

完整的数据归属、栏目与内容约定见[架构说明](docs/architecture.md)。

## 文件和 Git

安装脚本、校验值、版本文件和说明纳入 Git。以下内容可重建，已加入 `.gitignore`：

- `.tools/`：Node.js、uv、Python 运行时。
- `.venv/`：项目 Python 虚拟环境。
- `.cache/`：npm 和 uv 缓存。
- `node_modules/`、`.astro/`、`dist/`、`.work/`：后续依赖与构建产物。

换电脑后重新执行 `make setup`。虚拟环境包含本机路径，不应通过 Qsync 或其他同步服务在多台机器之间复用；每台机器独立克隆 Git 仓库更合适。移动工作目录后也应重新创建本地环境。

### 一键清理本地缓存

在项目根目录运行：

```sh
make clean
```

想先查看将删除哪些文件，可运行 `make clean DRY_RUN=1`。命令只处理本项目内的临时文件，不联网，也不提交、推送或发布。

| 范围 | 清理行为 |
| --- | --- |
| `.work/` | 删除测试网页、下载临时副本、同步候选、下载断点和验证日志；同步或候选合并应先完成 |
| `dist/` | 删除可重新构建的静态网站；正在运行 `make serve` 时保留 |
| `.cache/`、`.astro/`、Vite 缓存 | 删除闲置缓存；检测到运行中或状态无法确认的预览时，保留 Astro / Vite 缓存和预览记录 |
| 系统与 Python 临时文件 | 清理项目根目录和源码目录内的 `.DS_Store`、`__pycache__/`、`.pyc`、`.pyo`，包括 `schemas/` |
| `library-read-*` | 只删除项目根目录下的空临时目录，有内容的目录保留 |

源码、文章、素材、收藏 JSON、同步记录、文档、测试样例、Git、凭证、`.tools/`、`.venv/` 和已安装的 `node_modules/` 均保留。清理不会跟随目录符号链接去删除其目标中的文件。

运行中的 `make preview` 可以继续使用；静态预览还会保留 `dist/` 与 `.work/preview-dist/`。要进一步清掉这些被保留的产物，在预览终端按 Ctrl-C 后再执行一次 `make clean`。清理时不要同时运行构建、依赖安装或数据同步。之后可直接 `make preview`，或运行 `make build` 重新得到发布目录。

### Bangumi 本地数据

短评随 Bangumi 已完成收藏一起同步。在项目根目录运行下列命令即可。同步时自动读取 `BGM_API_KEY`，详见 [Bangumi 认证](#bangumi-认证)。普通预览和构建不需要认证。

Bangumi 收藏库已有 781 条真实公开已完成收藏及 781 张本地缩略图，按作品 ID 保存为 `data/bangumi/<subject_id>.json`，可直接用文本编辑器查看。图片放在同一数据库的 `thumbnails/` 子目录，由 JSON 相对路径引用。本地仅保留这份文本库与图片，不常驻 SQL／SQLite 文件。运行 `make bangumi-check` 校验，`make bangumi-test` 验证同步与离线还原能力；测试用临时数据库自动清理。这两个命令不需要新依赖或联网。完整性与独立重建结果见 [首次导入验收](docs/bangumi-import-audit.md)，字段与早期样本见 [收藏库样本](docs/bangumi-sample.md)。

| 模式 | 命令 | 行为 |
| --- | --- | --- |
| 增量新增 | `make bangumi-new` | 只拉取本地没有的已完成收藏，已有条目的 JSON 与缩略图不变 |
| 全量核对更新 | `make bangumi-update` | 核对全部当前已完成收藏，更新短评、评分、标签等变化，同时补入新增条目；未变化的记录不重写 |

**修改了旧短评，或给已有收藏补写短评时，使用 `make bangumi-update`。** 两种模式都以 Bangumi 来源为准，只同步当前已完成收藏；不会删除此次源站未出现的本地记录，不处理取消收藏或退出已完成状态。同步保存本地 JSON、缩略图和差异报告，不修改 Markdown 或美术素材，也不生成 SQL／SQLite。

中断后重新运行原命令可继续使用断点。若需要放弃分页缓存、重新抓取，添加 `FRESH=1`（增量命令同样支持）：

```sh
make bangumi-update FRESH=1
```

`FRESH=1` 重新获取分页数据，已有且来源相同的有效封面仍会复用；不会清空本地收藏库。

同步完成后运行 `make preview` 查看结果：启动时会从本地 JSON 全量重建收藏与短评；已运行的预览也会监听数据变化并刷新。运行 `make build` 生成正式 `dist/`。预览和构建只读取本地数据，不抓取 Bangumi；同步命令本身不会自动提交、推送或发布网站。

短评列表及分类筛选直接读取文本库；长文章直接维护 `content/posts/` 中的 Markdown 和配图，通过 `bgm` 与正文引用关联作品。数据归属见 [架构说明](docs/architecture.md)，目录操作见 [目录说明](docs/bangumi-catalogs.md)。

## 条目引用与目录同步

Markdown 中单独一段写 `[[bangumi:56706]]`，网页会显示本地封面与作品资料；在句子里使用则显示作品名称链接。下面另起一段写这份目录自己的评语即可，与收藏短评分开维护。

**连续放多张 Bangumi 卡片时，每个引用之间必须留至少一行空行**，让每个引用独占一段；只换行、不空行时，会渲染成同一段中的名称链接，不会生成独立卡片。引用与前后正文、评语之间也要留空行。例如：

```md
[[bangumi:56706]]

[[bangumi:129094]]
```

这条空行规则同样适用于角色和现实人物卡片。多歌曲播放列表则由**不留空行**的连续 `[[audio:…]]` 组成；音频引用之间留空行会分成独立播放器，完整写法见 [Markdown 音频播放器](#markdown-音频播放器)。

角色使用 `[[bangumi:character:100656]]`，现实人物使用 `[[bangumi:person:ID]]`。目录导入可保存已发现人物的 JSON 与本地图片；也可以按 key 单独下载后自己写入目录。它们与作品使用独立编号空间，目录评语仍写在 Markdown，人物数据不会混入作品评分统计。

目录中的作品若没有本地已完成收藏记录，导入会自动取得作品资料与本地封面，保存到 `data/bangumi/subjects/<id>.json`，同样生成 `[[bangumi:作品ID]]` 卡片；不会为它编造收藏状态、评分或短评。之后有真实收藏记录时，卡片优先使用收藏资料。独立下载使用 `npm run bangumi:entity -- 作品编号`。

```sh
# 在系统 Terminal、项目根目录执行；编号也可换成 https://bangumi.tv/index/66789
bash tools/env.sh run npm run catalog:sync -- 66789

# 单独下载角色；现实人物将 key 写成 person:编号，也可直接使用 Bangumi 链接
bash tools/env.sh run npm run bangumi:entity -- character:100656

# 离线新建自己的目录
bash tools/env.sh run npm run catalog:new -- "2026 年度作品记录"
```

目录同步和资料下载都使用[共用的 Bangumi 认证设置](#bangumi-认证)。`catalog:new` 离线新建不需要凭证。目录数量差额或人物不可见只作提示，仍保存已取得的作品和评语；终端、Markdown 注释和清单明确记录待补情况，人物可随后单独处理。人物命令只写 JSON／缩略图与本次清单，成功后打印可复制的 Markdown 引用；单项失败保留旧数据并继续。Token 无效、账号不符或作品 API 分页损坏仍停止。

每次只同步给出的目录。本地缺少收藏的作品会自动取得独立资料和封面；已有文章保持原样，重新同步有差异时生成候选供审阅合并，保留作者手写的人物与评语。首次导入都写为 `draft: true`，默认标签为 `杂谈`，用 `make preview` 检查后将需要发布的文章改为 `draft: false`。详细规则见 [条目引用与 Markdown 目录](docs/bangumi-catalogs.md)。

## 下载遇到问题

如果报 `Could not resolve host`，表示执行该命令的环境不能解析下载域名，不能据此认定 macOS 不兼容。先在系统 Terminal 运行 `make setup`；如果仍失败，检查本机网络或已有代理设置后重试。不要关闭 HTTPS 证书检查，也不需要重新登录 GitHub 来下载公开工具。

2026-12-12 已在 macOS 14.2.1 / Intel 上通过 Node.js/npm、uv、Python SSL 和 SQLite 的本地运行检查，网站依赖已安装并生成锁文件。检查覆盖中文及空格图片路径、详情图片、首页仅首篇摘要、旧网址和主动删除记录，以及正式构建过滤草稿。

用户已确认系统 Terminal 中的本地预览显示正常。如果自动执行环境出现 DNS 错误或监听端口的 `EPERM`，请改在系统 Terminal 执行联网命令及 `make preview`；这些限制与 macOS 或 Astro 的兼容性无关。

自动执行环境的文件监听检查返回过 `EMFILE`，因此这里未再次验证热更新；实际写作时以系统 Terminal 中的预览为准。

## 上游依据

- [Node.js 24 平台要求](https://github.com/nodejs/node/blob/v24.x/BUILDING.md)
- [Node.js 24.24.0 发布与校验值](https://nodejs.org/en/blog/release/v24.24.0/)
- [uv 0.13.14 发布](https://github.com/astral-sh/uv/releases/tag/0.13.14)
- [uv 管理 Python](https://docs.astral.sh/uv/guides/install-python/)
