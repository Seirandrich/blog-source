# 迁移与目录验收

后续变更：作者又要求删除《Markdown语法测试和简要说明》（`/post/test/`）。目前保留 17 篇旧文章和 1 个关于页；该文章原配图保留，交由美术任务处理。下面的 19 份内容及 135 个产物统计是这次删除之前的验收快照，公式验证已移入工具测试样例。

2026-12-12，对照旧 Gridea 目录的实际文件及首次迁移清单复核。本次只整理 `blog-source`，旧 Gridea 目录保持原样。此记录针对旧站内容迁移；Bangumi 收藏／日志同步和 GitHub Pages 自动发布仍是后续工作。

## 内容完整性

旧站共 21 份 Markdown：20 篇文章和 1 个关于页。按作者要求删除 2 篇后，保留 **18 篇文章及 1 个关于页**，没有其他文章遗漏。

- 17 份现有 Markdown 与首次迁入的 SHA-256 完全相同。
- 另外 2 份的元信息保持不变，正文只包含已记录的占位图替换：《GitS TVA-S2》4 处缺图及《2021年行将结束时的一点无病呻吟》1 处译稿链接。
- 《Notes of Mathematics》《Mikhail Gromov: Metric Everywhere》及其专属封面已删除，译稿 PDF 也已删除。
- 旧 404 按作者要求不迁入；新 `site/pages/404.astro` 使用共用小珂图片，生成 `/404.html`。
- 13 篇文章出现在首页和归档，5 篇隐藏文章保留直达网址；关于页单独展示并保留 `/post/about/` 跳转。
- `content/posts/test/` 是旧文章《Markdown语法测试和简要说明》，属于应保留的内容。工具用的测试草稿已经移至 `tools/fixtures/posts/local-preview/`。

首次迁移清单保存在 `data/migrations/gridea.json`。后续占位图替换、删除、归档和去重单独记录于 `data/migrations/gridea-adjustments.json`，没有改写原始迁移凭据。

对照旧目录复核的命令：

```sh
bash tools/env.sh run node tools/verify-migration.mjs /Users/seiran/Qsync/Gridea
```

该检查核对旧文和旧图片的完整文件清单，重放正文转换，比较元信息及资源摘要；日常构建无需旧目录。

## 图片与发布资源

原清单中的 55 条图片记录及 2 条附件记录均有对应处理。旧目录的 52 张 `post-images` 全部可追溯，包括随已删文章移除的 2 张封面；4 张旧站已丢失的 GitS 配图继续使用作者提供的占位图。

- 合并 3 份 SHA-256 完全相同的重复图片，保留原路径到现有文件的映射，减少 2,810,218 字节重复素材。
- 旧头像移出 `site/public/`，在 `media/legacy-unreferenced/` 归档；不再随网页发布。
- 日常网页未引用的图片仅有归档目录中的 2 张图，以及工具目录中的 1 张测试图。其他内容图片均被正文、封面或页面组件引用。
- 单张源码图片最大 2,965,918 字节；发布图片最大 1,744,796 字节，均低于 3,000,000 字节。
- 当前正式构建共 23 个 HTML 页面、51 张图片，全部产物 135 个文件、17,889,513 字节。链接、图片及 CSS 字体检查通过，未发现未引用的发布资源。
- 404 与文章中的小珂图片复用同一个生成资源。

## 不进入前端的文件

| 文件或目录 | 保留理由 |
| --- | --- |
| `AGENTS.md`、`README.md`、`docs/` | 项目规则、重建说明、迁移证据及维护文档 |
| `tools/`、`tools/fixtures/` | 环境、构建、校验、迁移工具与测试输入；测试样例仅由 `make smoke` 加载 |
| `data/migrations/`、`config/` | 原始迁移凭据、调整映射、删除清单及资源校验信息 |
| `media/legacy-unreferenced/1633869038838.webp` | 一张独立旧图，作为迁移素材归档保留 |
| `media/legacy-unreferenced/avatar.png` | 原头像归档，避免丢失原素材 |
| `media/fonts/` | 新加入的 Barlow Condensed、EB Garamond 字体与 OFL 许可证；本次验收结束时尚未被页面引用，保留为源素材，不发布 |
| `.tools/`、`.venv/`、`node_modules/` | 本机已安装的运行环境和依赖，保留使用；不纳入 Git，也不发布 |

这些文件有明确用途。文档、工具、测试输入和归档素材需要随源码提交 Git；运行环境与依赖按版本文件和锁文件重新安装。

## 验证结果

- `make smoke` 通过：SVG、图片路径、3 MB 边界、Markdown、草稿和首页摘要检查正常。
- `make build` 通过：Astro／TypeScript 0 错误、0 警告；日期换算的 7 项测试通过，正式输出不含测试草稿、已删除文章、旧头像或 PDF。
- 在独立目录仅复制可纳入 Git 的源码，没有复制原 `node_modules/` 或构建缓存；使用锁文件和本机 npm 下载缓存执行 `npm ci --offline --no-audit` 重新安装后，从零构建成功。
- 独立构建与工作区正式构建的 **135 个产物逐文件 SHA-256 完全一致**。该验证复用了已安装的 Node.js／Python 运行时，不需要 Gridea、线上图片服务或发布仓库。
- 在验证副本运行 `tools/clean.py` 后，所有源文件摘要保持不变，已安装依赖仍存在，构建产物和缓存已清除。

## 清理范围

本次清理移除旧构建副本、下载／图片处理缓存、日志、被删文章和 PDF 的临时备份、logo 选型对比页及无用空目录。测试文章移出日常内容目录，重复图片合并并留有映射。独立验证副本在使用后移除。

项目增加 `make clean`，清理 `.work/`、`.cache/`、`.astro/`、`dist/`、Vite 缓存和项目内的系统／Python 缓存文件。清理前停止预览；源码、Git、运行环境和已安装依赖保留。

整理完后，运行 `make preview` 可重新预览，运行 `make build` 可重新生成发布目录。构建和预览产生的新缓存属于正常运行产物，可再次用 `make clean` 清除。

本次验收记录不代表已经提交、推送或发布；当前工作区的完整变更仍需纳入源码仓库。

## 保留内容清单

| 标题 | 地址 | 可见性 |
| --- | --- | --- |
| 关于 | `/about/` | 独立关于页 |
| 2021年行将结束时的一点无病呻吟 | `/post/2021-final/` | 首页与归档 |
| 《艾比斯之梦》短评(兼谈《乐园追放》): 去他妈的日式美学! | `/post/ai_no_monogatari/` | 首页与归档 |
| 大众视角中的朱丝缇缇雅1 | `/post/free_will_soci/` | 仅直达／文内链接 |
| 附庸风雅小记(on going) | `/post/frei-aber-froh/` | 首页与归档 |
| GitS TVA-S2的一些遐想 | `/post/gits-tva-s2-de-yi-xie-xia-xiang/` | 首页与归档 |
| 别了, PS Audio Nuwave! | `/post/goodbye-nuwave/` | 首页与归档 |
| Old World Blues | `/post/index_of_the_old_times/` | 首页与归档 |
| 我从《科学问道》课程中所学到的 | `/post/kexuewendao/` | 仅直达／文内链接 |
| 转载: 超越自恋——科幻给文学的机会/刘慈欣 | `/post/liu-cixin-speech/` | 首页与归档 |
| 末人宣言 | `/post/Manifesto_of_der_letzte_Mensch/` | 首页与归档 |
| An Odyssey to Yharnam | `/post/odyssey_to_yanan/` | 仅直达／文内链接 |
| 拓扑考后的有病呻吟 | `/post/pains_after_topology/` | 仅直达／文内链接 |
| 为什么我决定从纯数学跑路 | `/post/run/` | 首页与归档 |
| Sennheiser线下门店半日游记 | `/post/sennheiser-trip/` | 首页与归档 |
| 小镇做题家会梦到西西弗的巨石吗? | `/post/sisyphus_in_town/` | 仅直达／文内链接 |
| 披着拟真游戏皮的王道系JRPG: 「王牌空战7: 未知空域」初见评测 | `/post/skies_unknown/` | 首页与归档 |
| Markdown语法测试和简要说明 | `/post/test/` | 首页与归档 |
| 2021冬 西安疫情封楼生存日记 | `/post/winter_under_plague_2021/` | 首页与归档 |
