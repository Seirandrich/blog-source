# blog 项目规则

## 源码仓库必须能还原前端

- `blog-source` 是博客前端的完整来源。克隆一个已提交的版本后，应能执行 `make setup`、`make deps`、`make build` 得到可独立发布的 `dist/`。
- 页面、样式、浏览器脚本、Markdown、所需图片、数据快照、配置和构建工具都保存在仓库内。不能依赖旧 Gridea 工作目录、发布仓库里的手工改动或本机缓存中的独有文件。
- `dist/`、`.work/`、`.astro/`、`.cache/`、`node_modules/`、`.tools/` 和 `.venv/` 是可重建产物，不纳入 Git。不要只修改生成文件。
- 工具版本与直接依赖固定；依赖变更时同步更新 `package.json` 和 `package-lock.json`。首次安装可以联网，普通构建使用本地源码和已安装的依赖。
- Bangumi 等外部数据在显式同步阶段获取并保存；构建不抓取源站。Eora 日期表和换算代码也必须随源码保存，页面运行时不请求日期服务。
- Bangumi 收藏数据库本体必须是可直接阅读的格式化 UTF-8 JSON，以作品 ID 为 key，每部作品一份文件保存收藏、评分、标签和短评。本地收藏库只保留 JSON 与缩略图，不常驻 SQL／SQLite 文件；日常同步和构建不生成数据库。保留 schema 和离线导出能力，只有明确需要时指定输出目录，测试中的临时数据库结束后清理。网页可直接读取文本库。长日志直接作为 Markdown 长文章，通过 `bgm` 引用这些 key；正文不放入收藏库，也不另建长期日志正文库。数据、schema、格式版本与校验／导出工具均需随 Git 保存。
- 本地收藏库目录、脚本和命令使用完整名称 `bangumi`。每个作品保存为 `data/bangumi/<subject_id>.json`，缩略图集中放在 `data/bangumi/thumbnails/<subject_id>.<扩展名>`；JSON 以相对于自身的路径关联图片，例如 `thumbnails/56706.jpg`。图片文件与 JSON 一起进入 Git，不能仅保留远端图片地址。
- 目录引用但本地没有已完成收藏记录的作品，导入时自动下载公共资料与封面，保存为 `data/bangumi/subjects/<id>.json` 和 `thumbnails/subject-<id>.*`。该记录只有作品资料，不创建评分、短评或收藏状态，不计入已完成收藏统计；本地缺记录不能被描述成源站未收藏。正文仍使用 `[[bangumi:作品ID]]`，先读取根目录的真实收藏，缺少时读取 `subjects/` 资料；新增／更新收藏扫描不受这些资料 key 影响。JSON schema、校验、显式 SQL 导出和前端缓存摘要都必须包含此类记录。资料或图片抓取失败提示并记录，保留已有内容，后续可重试。
- 目录引用的角色／现实人物也保存在同一文本库，分别使用 `characters/<id>.json`、`persons/<id>.json`，图片为 `thumbnails/character-<id>.*`、`thumbnails/person-<id>.*`。类型与编号共同标识一条记录，不能与同号作品混淆，也不伪造作品评分或已完成状态。目录导入可自动同步已发现的人物，也可用 `npm run bangumi:entity -- character:ID`／`person:ID` 单独下载，再由作者手动写入 Markdown。人物命令不修改文章；不指定来源目录时 `catalog_ids` 为空数组。目录评语仍只长期保存于 Markdown。格式、校验和显式 SQL 导出必须覆盖这些记录。
- Bangumi 短评属于条目收藏记录，日期使用收藏网页显示的时间，首页最近短评按该日期排序。本轮只处理当前已完成收藏，不设计取消收藏、退出已完成状态或历史状态追踪。
- 收藏同步分为 `make bangumi-new`（仅新增本地没有的 key）与 `make bangumi-update`（比较并更新当前已完成收藏，含新增）。后者以 Bangumi 来源字段覆盖本地收藏 JSON，记录字段差异；未变化文件不重写，不删除源站此次未出现的本地记录。`make bangumi-sync` 是更新模式的兼容入口。两种模式都不修改 Markdown 或美术素材。
- 正文和目录以 `[[bangumi:作品ID]]` 引用本地收藏。独立一段生成带本地封面的作品卡片，行内生成名称链接；普通 Markdown 链接不自动转卡片。目录正文、顺序和逐项评语保存在 Markdown，通过 `npm run catalog:new`／`catalog:import` 管理；再次导入有差异时仅生成候选，不覆盖改文。构建须把被引用 JSON 纳入内容缓存摘要，规则见 `docs/bangumi-catalogs.md`。
- 角色引用使用 `[[bangumi:character:ID]]`，现实人物使用 `[[bangumi:person:ID]]`；`bgm` 可混合数字作品 ID 与 `"character:ID"`／`"person:ID"`。按作者最新要求，目录 API 未返回人物或网页不可读时，保存已取得的作品与评语为草稿，在终端、Markdown 注释和导入清单明确记录未取得数量，正常继续，不猜测缺项身份，也不声称完整迁移。已知人物资料抓取失败时保留有效旧卡片或名称链接与目录评语。人物单独下载失败同样提示、记录并跳过；Token 无效、账号不符或作品 API 分页损坏仍停止。作者随后按 key 下载人物并手动写入目录；再次同步不覆盖这些手写内容。无需网页 Cookie。
- 本轮 Bangumi 目录只迁移 2022—2025 年终总结，年份与 ID 在 `config/bangumi-annual-catalogs.json`。`npm run catalog:annual` 只补入这份清单中尚未存在的文章，不自动遍历其他目录；首次导入为草稿。`catalog:sync`／`catalog:import`／`catalog:annual` 新生成的 Bangumi 目录草稿或候选默认带主题标签 `杂谈`；已有文章与手写标签仍按不覆盖规则保留。
- 新增、修改和删除的源码及素材应作为完整变更纳入版本管理；未提交的工作区只能在本机重建，不能声称远端已保存。
- Bangumi 日志按作者最新决定仅做一次性迁移，用 `npm run blog:migrate` 转为 Markdown 草稿及同目录图片，之后直接维护 Markdown，不设计日志定时或增量同步；重跑跳过已存在的原日志 ID，不覆盖本地正文。关联作品在文末 `## 关联条目` 下按原顺序以独立段落 `[[bangumi:作品ID]]` 展示；本地缺少的作品先补资料与封面，不伪造收藏状态。HTML 与下载断点只在 `.work/bangumi-blogs/`，不长期另存日志正文。规则见 `docs/bangumi-blogs.md`。
- 重建步骤、平台支持范围、验收标准及提交／推送／发布的区别见 `docs/rebuild.md`；修改构建链路时同步维护该文档。

## 修改与验证

- 保留工作区内已有修改，避免覆盖其他进行中的工作。
- 文章发布日期使用 Markdown 中明确记录的时间与时区；顶部“今日日期”是独立的显示功能。
- `npm run drafts:publish` 是显式的本地批量转正式操作，只将 `content/posts/**/index.md` 和 `content/about/index.md` 元信息中的 `draft: true` 改为 `false`；`-- --dry-run` 只列出文件。正文、注释、日期、标签、`unlisted` 等字段保留，已正式文稿不重写，测试样例和同步候选不参与。普通构建不执行此操作，命令不自动提交、推送或部署。
- 日期栏以北京时间（UTC+08:00）为基准；现实每年的实际时长等比例映射到 Eora 的 334 天，规则见 `docs/eora-calendar.md`。
- 按改动运行 `make check`、`make smoke`、`make build`。涉及源码完整性或依赖时，在独立目录中仅复制可纳入 Git 的源码、按锁文件安装依赖并重建，不能复制旧 `dist/` 或旧 `node_modules/` 来代替验证。
- 其他内容、数据归属和迁移约定见 `docs/architecture.md`；依赖维护见 `docs/dependencies.md`。
