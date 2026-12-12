# 条目引用与 Markdown 目录

## 写法

```md
# 我的年度作品记录

这里是目录简介。

## 游戏

[[bangumi:56706]]

这里写这份目录里的独立评语，可以 **强调**，也可以分段。

正文中也可以提到 [[bangumi:56706]]，不必另外写名称。

[[bangumi:character:100656]]

这里写这份目录对爱露纱蕾的评语。
```

- 引用独占一段时生成作品卡片：本地封面、作品名、类别与简介。卡片不展示 Bangumi 编号，名称保留原条目链接；编号只用于源码引用、数据关联与链接。与前后文字空一行。
- 引用在一句话里时生成作品名称链接。网页中的作品链接通向 Bangumi 原条目；源 Markdown 不需要输入 URL。
- 作品、角色与人物名称统一展示 JSON 中的本名 `name`，包括卡片、行内链接和图片替代文本；短评页与首页最近短评也使用本名。中文名 `name_cn` 继续保存在数据中，短评搜索同时支持本名和中文名。
- 普通 Markdown 链接保持原样。代码块和行内代码中的示例不解析。
- 目录评语写在引用下面，顺序由 Markdown 决定，不按收藏日期、类型或评分重排。
- 卡片不自动插入收藏短评或当前评分。当年评价、当年评分写在 Markdown 中，更新收藏不会改这些文字。
- key 不存在、格式错误、引用未闭合或图片路径失效时，检查／构建报错。目录同步会先把本地收藏之外的作品资料下载入库再生成卡片；不能只手写一个尚未入库的 key。
- JSON 的 `local_path: null` 表示仍未取得图片，卡片只展示现有资料。

编译器只读取本地 JSON 与图片。封面通过 Astro 图片流程发布为独立资源，不访问源站；重复引用复用资源。源码 Markdown 不必保存图片路径，整个仓库移动后可重建。

## 收藏之外的作品

目录中的作品不必已经存在于本地已完成收藏。导入器发现缺少根目录 `data/bangumi/<id>.json` 时，会用同一枚 Token 请求作品 API，保存独立资料：

| 内容 | 路径／规则 |
| --- | --- |
| 作品资料 JSON | `data/bangumi/subjects/<id>.json`，`entity_type: "subject"`，保留作品类型、名称、简介、infobox 与来源 |
| 本地封面 | `data/bangumi/thumbnails/subject-<id>.*`，JSON 用 `../thumbnails/subject-<id>.*` 关联 |
| Markdown 卡片 | 仍为 `[[bangumi:作品ID]]`，不增加另一套作品 key |
| 我的收藏 | 不创建，资料中没有 `collection`、评分或收藏短评，不计入已完成数量 |

真实收藏记录与引用资料分开保存；卡片优先读根目录的真实收藏，缺少时读 `subjects/`。`make bangumi-new`／`bangumi-update` 仍检查根目录收藏 key，因此不会因提前下载了作品资料而跳过后来新增的已完成收藏。普通构建不补抓源站。

也可单独执行 `npm run bangumi:add -- 409702`，按数字 ID 通过 API 下载作品资料与本地封面，支持一次提供多个 ID；`npm run bangumi:entity -- subject:409702` 或传入作品链接仍可使用。目录自动同步会记录来源目录 ID；独立下载可选 `--catalog`。资料无法取得时保留名称链接与目录评语，记录在 `pending_entities`；封面暂缺时保留资料和 `null` 图片路径。两者均可重试，不伪造收藏。标题曾是普通链接的已有文章，在重新同步后会得到包含卡片引用的候选 Markdown，原文和手工补写内容保留。

## 角色与现实人物

| 数据 | JSON | 引用写法 |
| --- | --- | --- |
| 已完成作品收藏 | `data/bangumi/56706.json` | `[[bangumi:56706]]` |
| 角色 | `data/bangumi/characters/100656.json` | `[[bangumi:character:100656]]` |
| 现实人物 | `data/bangumi/persons/<ID>.json` | `[[bangumi:person:ID]]` |

类型和 ID 一起构成 key，因此同号作品、角色和人物不会覆盖。角色图片保存为 `data/bangumi/thumbnails/character-100656.jpg`，JSON 使用 `../thumbnails/character-100656.jpg` 引用；人物图片同理加 `person-` 前缀。图片仍受 3 MB 上限约束。

角色／人物记录只保存名称、中文名、简介、原始结构化 infobox、图片和已知来源目录 ID，没有虚构的作品评分、短评或“已完成”状态，不计入 781 条作品收藏。自己的年度评语留在目录 Markdown。只抓取目录中发现的或作者明确给出的角色／人物 key，不扩展为全站人物爬虫。单独添加时不要求先关联目录，`source.catalog_ids` 可以是空数组。

`make bangumi-check` 一并校验收藏、独立作品资料与角色／人物。`tools/bangumi.py export --output-dir <目录>` 的显式导出包含独立的 `catalog_entities` 表（`subject`／`character`／`person`）及可完整还原的 JSON；日常构建和同步仍不创建 SQL／SQLite 文件。

正文 key 自动加入文章的 `bgm` 关联集合；frontmatter 的 `bgm: [...]` 仍能表达正文没有出现的关联。自动结果不写回 Markdown。首页摘要显示作品名，不显示标记；作品反向索引页面仍待接入。

例如 `bgm: [56706, "character:100656"]`。数字继续表示作品；角色／人物使用带类型的字符串。

Markdown 缓存包含引用 JSON 的摘要，资料更新后重新构建会更新卡片；开发预览监听 JSON 变化并重新加载关联文章。

## 手动添加人物 key

输入个人 **Access Token** 即可，不需要网页 Cookie。该 Token 可以读取单个人物的资料；目录作品接口不提供完整人物清单，所以也支持由作者给出 key、自己编辑 Markdown。

```sh
# 在项目根目录执行；虚构角色
bash tools/env.sh run npm run bangumi:entity -- character:100656

# 同样支持直接粘贴条目链接
bash tools/env.sh run npm run bangumi:entity -- https://bangumi.tv/character/100656
```

现实人物写成 `person:编号`，独立作品资料写成 `subject:编号`。可在一条命令后给出多个 key，一次输入 Token；重复 key 自动去重。`bangumi:entity` 必须带类型或使用原站链接，避免同号作品、角色和人物混淆；专用于作品的 `bangumi:add` 则接受纯数字 ID，作品在 Markdown 中仍用数字 key。可选 `--catalog 66789` 只把来源目录 ID 记录在 JSON 中，不会替你修改该目录文章。

成功后自动保存 JSON 与不超过 3 MB 的本地缩略图，并输出引用写法。之后在 Typora 中自己写：

```md
[[bangumi:character:100656]]

这里写我在这份目录中的评语。
```

不必再手动改 `bgm`：正文 key 会在编译时并入关联索引。此命令不修改 Markdown、作品收藏或美术素材；已有 key 会检查资料更新，JSON 无变化时不重写，有效同源图片复用，不添加虚假的来源目录。

单个人物不可见、ID 不存在或暂时抓不到时，终端给出提示并继续其他 key，命令正常结束；不会生成假资料。图片缺失可先保存真实文本资料及 `local_path: null`，卡片暂不显示图片。下载失败保留有效旧数据。最新一次结果保存在 `data/imports/bangumi/entities-latest.json`，包含成功项、未取得项和待补图片，不保存 Token。账号不符或 Token 失效仍停止；修正后重跑对应 key 即可。

## npm 命令

在项目根目录先运行 `make shell`，使用项目 npm 和 Python。也可以给命令加 `bash tools/env.sh run` 前缀。

离线新建目录：

```sh
npm run catalog:new -- "2026 年度作品记录"
# 可选固定网址：
npm run catalog:new -- "2026 年度作品记录" --slug annual-2026
```

自动创建 `content/posts/<固定标识>/index.md`，写入固定 ID、slug、北京时间日期和 `draft: true`。使用 Typora 编辑即可。

本次只迁移 2022—2025 四份年终总结，范围保存在 `config/bangumi-annual-catalogs.json`：

| 年份 | Bangumi 目录 ID |
| --- | --- |
| 2022 | 42127 |
| 2023 | 51838 |
| 2024 | 66789 |
| 2025 | 86981 |

一次补齐这份清单：

```sh
npm run catalog:annual
```

只请求这四个 ID，不枚举或导入其他目录。已有 Markdown 原样保留；只为尚未导入的年份抓取，一次输入 Token。中途失败可重跑，成功生成的文章会跳过。四篇都存在时不会要求 Token，也不联网。修改清单会改变下次批量导入的范围；它不是网站全部文章的发布白名单。

某一年的目录总数大于作品接口数量时，先保存 `.work/bangumi-catalog/<id>/diagnostic.json`，再尝试从可读取的网页补齐角色／人物。网页补齐不可用时，**仍保存已经取得的作品和目录评语为草稿，正常继续后续年份并返回成功退出码**。终端、Markdown 开头的 HTML 注释及正式导入清单都明确记录未取得数量；注释不显示在前端。作者可随后下载人物 key、手动补入目录，再删除已处理的待补注释。数量差额不一定全是人物，不猜测身份或宣称完整迁移。API 作品分页不全、总数小于作品数、账号或认证错误仍停止任务。

明确指定单个目录导入或检查远端变化：

```sh
npm run catalog:sync -- 66789
```

旧命令 `npm run catalog:import -- 66789` 与 `catalog:sync` 等价。在 Terminal 隐藏输入 `seiran` 的有效 Token，不需要 Cookie。仅向认证 API 发 GET 请求，核对账号与目录创建者；令牌只在进程内存中使用，不保存或打印。角色／人物资料从 `/v0/characters/<id>` 或 `/v0/persons/<id>` 获取；图片使用不带令牌的独立下载器。不修改已有作品收藏或 Bangumi 上的目录。

作品 API 分页完整后，保存为 `content/posts/bangumi-index-66789/index.md`。保留标题、简介、原始创建时间、来源 ID／URL、更新时间、已取得项目的顺序及逐项评语；已有本地收藏或已自动取得独立作品资料的项目写成 `[[bangumi:ID]]`。未取得的角色可以之后手动补入。

新建和首次导入都是草稿，通过 `make preview` 查看。检查后将 `draft: true` 改成 `false`，正式构建才发布。移动目录不会改变 frontmatter 中的固定 slug。

需要一次转正式时运行 `npm run drafts:publish`；加 `-- --dry-run` 只查看清单。该命令处理所有文章及关于页的草稿，包括这些目录，只修改发布标记；之后再执行构建与 Git 发布流程。

从 Bangumi 导入的目录默认写入 `tags: ["杂谈"]`，适用于 `catalog:sync`、`catalog:import` 和 `catalog:annual` 新生成的草稿或候选。已有文章仍受不覆盖规则保护，手写标签保留；离线 `catalog:new` 的标签继续由作者填写。

再次导入：相同内容不重写；有差异时保留原文，将候选正文和差异写入 `.work/bangumi-catalog/<id>/index.md` 与 `changes.diff`，退出码为 2，供手动审阅合并。你手动插入的人物卡片和评语不会被覆盖。批量 `catalog:annual` 直接跳过已有文章；需要重新核对单篇才使用 `catalog:sync`。

`data/imports/bangumi/catalog-<id>.json` 只记录来源、顺序、数量、摘要及待补情况。`source_total` 是当次源目录总数，`record_count` 是写入候选文章的项目数，`content_complete`／`unreturned_item_count` 表示当次是否取得全部项目；`pending_entities` 和 `pending_entity_thumbnails` 分别记录资料与图片待补。兼容字段 `uncollected_subject_ids` 仅表示没有本地已完成收藏记录，不断言源站收藏状态，也不表示作品资料下载失败。清单是抓取时的快照，不会因作者后来手动补文而自动改变。目录正文只长期保存在 Markdown，不维护第二份目录正文 JSON，不生成 SQL／SQLite。

## 可选的网页补齐

不要求作者提供网页登录 Cookie，也不要求逐项发截图。默认以 API 已取得的作品生成草稿，缺失人物由作者使用上面的独立命令下载、补写。已有网页补齐能力仍可使用，失败只提示：

1. 可读取的完整目录网页核对作者、标题、目录 ID、更新时间、总数与所有作品 ID；按网页顺序加入角色／人物及其评语。
2. 若本地已有 `.work/bangumi-catalog/<id>/page.html`，导入器优先读取它。该文件只在导入时使用，不提交 Git；过期、错误账号、分类子页或不完整页面不会用于补录。API Token 不是网页登录 Cookie，不发送到网页或图片站。
3. 作者明确提供的旧版一次性 `supplement.json` 仍可读取：只有来源、目录、作者、数量与当前 API 一致才使用，成功创建文章后移除。这是兼容已有补录，不是日常必需步骤。

从清单发现角色后，导入尝试补齐资料与本地图片。已存在的角色仍核对资料，未变化 JSON 不重写，相同有效图片复用。人物资料不可用时，保留有效旧卡片；没有本地记录则保留原站名称链接和目录评语，不创建无法构建的 key 引用。图片下载失败保留有效旧图；没有旧图时保存 `null`，在清单记录待补图片。独立 `bangumi:entity` 命令可重试。批量 `catalog:annual` 只补入缺少的文章，跳过已有文章时也不刷新其角色。

## 导入边界

- 没有本地已完成收藏记录的作品：自动下载作品资料与封面，生成 key 卡片；只有资料仍不可用时才保留普通链接与评语。单独统计引用资料，不创建虚假收藏。
- 作品分页必须完整；目录总数的差额则记录为待补，允许先生成草稿。角色／人物资料抓取失败不阻断目录导入，不把未取得项当作成功保存。官方已记录 [角色计入目录总数、但作品接口不返回角色的限制](https://github.com/bangumi/api/issues/243)。
- 保留 API 分页提供的次序，结束时复核目录信息、首页次序与评语；不承诺源站提供事务快照。
- `[b]`、`[i]`、`[s]` 转成 Markdown；其他 BBCode 保留原文标记。源站 HTML 和图片标记按文字保留，不引入未经检查的外部图片。
- 已完整导入 2022（`42127`，10 项）、2023（`51838`，9 项）和 2025（`86981`，6 项），当前均为草稿。2023 包含 8 部作品与角色 `character:100656`（Arueshalae／爱露纱蕾）；角色资料、36,369 字节缩略图及作者截图中的年度评语均已保存，一次性补录已移除。OST `409344` 的独立作品资料与 21,534 字节本地缩略图已于 2026-12-13 保存，原文链接已改为数字 key 卡片，完整评语保留。此次 API 候选只有 8 部作品，未返回的角色沿用原 Markdown 中已核对的第 9 项；导入清单仍如实记录此次 API 的 8／9 项结果，不用候选全文覆盖原文章。
- 2024（`66789`）已于 2026-12-13 保存 6 个作品项目，总数 7，尚有 1 项未取得；当前为草稿。`409702`、`503675` 的独立作品 JSON 和本地封面均已下载，正文六项全部使用数字 key 卡片；这两部作品没有本地已完成收藏记录，不添加收藏状态。缺少的角色由作者按 key 下载并补入；无需等匿名网页可见。

## 验证

```sh
npm run catalog:test
make check
make smoke
make build
```

覆盖本地图片、行内／代码引用、错误 key、元信息转义、目录顺序、时间、缺失收藏、数量差额生成草稿、网页登录不可用、独立人物下载、单项失败继续、账号不符、作品分页损坏及不覆盖手写人物。烟雾测试包含独立目录样例，正式构建不发布它。

已确认的短评页面规划是影视、游戏、书籍、音乐四排，分类地址为 `/reviews/anime/`、`/reviews/game/`、`/reviews/book/`、`/reviews/music/`。它们和目录引用共用收藏数据；此处的目录工具不代表四排页面已完成。
