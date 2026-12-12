# Bangumi 日志一次性迁移

2026-12-13：作者决定只迁移现有公开日志；今后新长文章直接以 Markdown 写作。这里记录一次性迁移工具及验收方式，不建立日志增量同步、定时任务或另一份长期正文库。收藏与短评、年度目录仍使用各自的工具。

## 本次结果

- 已迁入全部 13 篇公开日志，ID 与两页原站清单逐项一致；标题、北京时间日期、正文文字和图片引用已核对。没有与现存旧博客文章重复的项目。
- 保留 14 张原站图片；《Quiet Days》（349205）的 13 张 sda1 图片按作者要求改为可爱小珂占位。占位只保存一份副本、多处引用，原图地址保存在 Markdown 注释和迁移清单。规则在 `config/bangumi-blog-migration.json`，不自动套用到其他日志或图床。
- 本次新增 15 个实际图片文件，共 1,023,093 字节；最大单张 138,390 字节，均低于 3 MB。未修改现有美术源文件。
- 6 个关联作品的独立资料及本地封面已补齐：`77121`、`77122`、`82315`、`293916`、`1529`、`14271`。资料在 `data/bangumi/subjects/`，图片在 `thumbnails/subject-<ID>.jpg`，没有新增评分或收藏状态。12 篇带关联作品的日志已在 `## 关联条目` 下改为共 22 个 `[[bangumi:ID]]` 卡片引用，并将关联写入 `bgm`；没有关联的那篇不添加空标题。
- 截至核对时，作者已将先迁入的 12 篇改为正式；这些标记已保留。最后补入的《Quiet Days》仍为草稿。迁移工具不会修改已有文章的发布状态。
- 5 项 Python 采集测试、5 项 Markdown 迁移测试通过；新增覆盖关联卡片使用本地封面、缺资料显式保留链接的检查。`make check`、`make smoke`、`make build` 通过。浏览器核对了小珂占位、原图、引文、删除线和折叠文字。
- 独立目录仅复制可纳入 Git 的源码后，`npm ci --offline` 因本机缓存缺少 `zwitch@2.0.4` 返回 `ENOTCACHED`，因此本次没有宣称全新安装后的独立构建已通过。现有依赖环境中的检查、预览构建和正式构建均通过；首次换机安装仍需要正常联网。

`data/imports/bangumi/blogs-migration.json` 中的 `content_complete: true` 表示正文已处理完毕；关联资料补齐后，`complete: true` 且 `pending_subject_ids: []`。`placeholder_count: 13` 明确表示占位数量，不能将其说成原图已经找回。本次只完成本地迁移，没有提交、推送或部署。

本次抓取与转换用的 `.work/bangumi-blogs/` 已在核对完成后清理；源码中的 Markdown、图片和清单保留。其他任务的预览、缓存和临时区不在这次清理范围内。

## 执行

在项目根目录、完成 `make setup` 与 `make deps` 后运行：

```sh
bash tools/env.sh run npm run blog:migrate
```

脚本匿名读取 `https://bangumi.tv/user/seiran/blog` 及后续分页，再读取各篇公开日志。无需 Token、Cookie 或 Google Keep 授权。采集时检查作者、标题、原日期和分页唯一 ID，并复核首页；错误页面不当作空文章，不混入他人回复。当前人工检查能看到 13 篇、两页；真实迁移是否完整仍以运行清单与核对结果为准。

网络失败后使用 `npm run blog:migrate -- --resume`，复用已取得的正文和图片，并重新核对列表。也可先 `npm run blog:fetch` 下载，再 `npm run blog:migrate -- --offline` 转换；这方便联网终端下载、离线环境核对。没有成功下载清单时不会创建文章。

## 最终保存

- `content/posts/bangumi-blog-<ID>/index.md`：正文为 Markdown；保留标题、固定 slug、原日期与 `+08:00` 时区。新文章为 `draft: true`，主题标签默认 `杂谈`，原站标签在 `source.tags`。
- `images/`：该文章的实际配图，Markdown 使用同目录相对路径；复用项目现有压缩工具，单张不超过 3,000,000 字节。正文文字、图片地址和下载摘要均核对后才写入文章。
- `source`：`kind: bangumi-blog`、原日志 ID、URL、账号、日期精度（分钟）和原站标签，仅用于来源与去重。
- `bgm`：日志网页明确列出的关联作品中，本地具有有效收藏或独立资料的 key。未在本地取得的关联保留名称与原站链接，并写入待补清单，不凭空创建收藏。
- 正文末尾以 `## 关联条目` 单独成节，按原站顺序每项独立一段写 `[[bangumi:作品ID]]`，编译为本地封面卡片；没有关联的日志不添加空标题。正文原有的普通链接保持原样。缺少本地资料时暂留名称链接并记录待补，补齐资料后再转换为卡片。
- `data/imports/bangumi/blogs-migration.json`：文章路径、日期、图片来源／大小／摘要、去重与失败情况，不保存正文。

HTML、下载原图和临时转换数据只存入 `.work/bangumi-blogs/`。不纳入 Git、不进入收藏 JSON、不生成 SQL。网站构建只需 Markdown、本地图片和引用的 Bangumi 文本记录；普通构建不运行迁移器。

只有 `config/bangumi-blog-migration.json` 中列明的作者指定图片才允许用占位；下载器不会请求这些原图，清单标记 `author_approved_placeholder` 与 `original_downloaded: false`。其他下载失败仍停止对应文章，不擅自扩大占位范围。

## 一次性与不覆盖

已存在相同 `source.kind`、`source.id` 的文章直接跳过；不再次拉取改文合并，不生成源站更新候选。若只有标题或正文相符，先报告疑似重复，不自动生成第二篇，也不把正文中的普通 Bangumi 链接误认作来源。作者以前删除的文章按删除清单跳过。

新文稿在临时区完成转换、文字核对及全部配图压缩后才写入内容目录。缺图片、错误响应、损坏缓存或无法转换的复杂结构不会静默通过。退出码 `0` 表示本次清单处理完毕；`1` 表示下载或启动失败；`2` 表示已有结果但仍有待核对项。终端与清单会说明是哪一篇。

导入后可在 Typora 中自由改写；重跑迁移器不会撤销这些修改。需要回收原站后来的某段修改时，由作者手动复制整理，无须维护同步状态。

## 验收

离线工具测试：

```sh
bash tools/env.sh run python -B tools/test-bangumi-blogs.py
bash tools/env.sh run node --test tools/test-blog-migration.mjs
```

检查清单的日志 ID 与原站分页一致，逐篇核对标题、时间、正文、配图和关联。随后执行 `make check`、`make smoke`、`make build`。`make smoke` 包含草稿输出；正式构建排除草稿。确认后手动转正式或运行 `npm run drafts:publish`；该命令会处理所有草稿，执行前可用 `-- --dry-run` 查看范围。

迁移命令不提交 Git、不推送、不部署。迁移清单、Markdown、图片、来源格式和工具要一起纳入版本管理，才能从别处重建。确认不再需要排查后，可清理这次 `.work/bangumi-blogs/`；清理前不要删除尚未处理的失败下载。
