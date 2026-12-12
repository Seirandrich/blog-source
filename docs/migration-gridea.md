# Gridea 迁移记录

2026-12-12，从 `/Users/seiran/Qsync/Gridea` 导入。旧目录只读，未修改或删除。

## 导入结果

| 项目 | 结果 |
| --- | --- |
| Markdown | 20 篇文章及 1 个关于页 |
| 文章网址 | 保留全部 21 个 `/post/<slug>/`；关于页跳转至 `/about/` |
| 元信息 | 保留标题、日期、标签、置顶与隐藏列表状态；旧日期无时区，按 Asia/Shanghai 的 +08:00 明确保存 |
| 图片文件 | 55 个：旧 `post-images/` 52 个、外部图片 2 个、头像 1 个 |
| 图片体积 | 255,954,396 → 47,718,238 字节，减少约 81.4% |
| 单张最大 | 2,965,918 字节，低于 3,000,000 字节 |
| 正式网站 | 24 个 HTML 页面（含关于页旧地址跳转），合计 18,441,872 字节；52 张发布图片最大 1,744,796 字节 |
| 图片处理 | 39 个 WebP quality 90，7 个无损 WebP，9 个保留原文件；没有降低像素分辨率，2 张 EXIF 旋转图转正 |
| 其他资源 | 收回 1 个外链 PDF，保留 favicon；原来未被正文使用的图片移至 `media/legacy-unreferenced/`，不发布 |

上述体积按实际文件计数，包含重复素材；内容哈希去重后有 52 张独立图片，250,170,086 → 44,908,020 字节。小型中文图片测试草稿以及 favicon 不计入 55 张迁移图片统计；它们也接受 3 MB 检查。

文章自己的图片就在 `index.md` 旁边，正文使用相对路径。原始 Gridea 工作目录保留完整高体积素材；新仓库保存压缩后可独立使用的版本。只复制文章与素材，未复制旧配置中的账号凭证、Git 仓库或生成目录。

## 正文处理

- 原文字句保留；只重写本地图片、站内文章和已收回 PDF 的链接。
- `@[toc]` 转为 `toc: true`，按正文标题生成目录。
- 原来的单行 `$$…$$` 独立公式转换成标准多行围栏，公式内容不变。
- 修复《末人宣言》中一处 `(url=https://…)` 的无效链接。这个 Bangumi 链接是引用，不能据此当作该文的原日志 ID。
- 保留 HTML 音乐播放器和地图嵌入；这些第三方播放器仍依赖对应网站。
- 5 篇隐藏文章仍可通过原网址和《Old World Blues》访问，首页/归档不直接列出。关于页独立展示。
- 关于页的个人介绍沿用旧文，未推断或更新其中的经历和联系方式。

公式由 KaTeX 在构建时渲染；CSS 和字体从 npm 依赖编译到本地站点，无公式 CDN 请求。构建不会修改 Markdown，也不会访问 Gridea、Bangumi 或旧图片站。

## 已知缺图

《GitS TVA-S2的一些遐想》的以下文件在旧目录、发布仓库及对应路径的提交历史中缺失。2026-12-12 直接打开 github.io 原文，四个图片元素加载结束后的自然宽高均为 0；文章正文可以读取。

- `1665752145235.jpg`
- `1665752169804.jpg`
- `1665752197309.jpg`
- `1665752244199.jpg`

首次导入时在原位置保留“配图暂缺，待补”文字和记录原 URL 的 Markdown 注释。随后用户提供 `cuteCarlottaPlaceHolder.jpg`，已整理到 `media/shared/cute-carlotta-placeholder.jpg`，四处缺图改为引用这张共用占位图，原 URL 注释继续保留。没有生成或猜测原图。除此以外，引用图片均已存入本仓库。

## 检查与复现

日常检查和构建：

```sh
make check
make smoke
make build
```

`make check` 检查源码图片大小、图片路径及精确大小写、重复 slug/ID、标题和含时区日期，再检查 Astro 类型。`make smoke` 额外覆盖缺图、引用式/HTML 图片、3 MB 边界、EXIF 旋转、透明度和草稿构建。`make build` 检查所有本地文章/资源链接、CSS 字体、原文网址、数学公式、草稿过滤与成品图片大小。

本次 `make smoke`、`make build` 与逐篇原文摘要/正文转换验收均已通过。类型检查为 0 错误、0 警告；安装新增 KaTeX 后，系统 Terminal 的 npm 审计显示 0 漏洞。

首次验收还将源码复制到独立临时目录，不带 Gridea、`node_modules` 或 Astro 构建缓存，用现有 npm 下载缓存执行 `npm ci --offline --no-audit`，重新完成正式构建和资源检查。当时两次生成的 138 个发布文件逐个 SHA-256 完全一致。此检查复用已安装的 Node.js/Python 运行时，不需要旧站或外部图片服务。临时副本和日志现已清理，后续复核见 [迁移与目录验收](migration-audit.md)。

对照旧目录核对迁移（只用于迁移验收，普通构建无需旧目录）：

```sh
bash tools/env.sh run node tools/verify-migration.mjs /Users/seiran/Qsync/Gridea
```

`data/migrations/gridea.json` 保存原文及迁入正文 SHA-256、允许的每项正文转换、每张图片原始/输出摘要、尺寸、方法和缺图记录。这是首次迁移的历史凭据；以后正常修改文章不需要修改它。

`data/migrations/gridea-adjustments.json` 单独记录作者批准的占位图替换、附件删除、归档和重复资源合并，不改写首次导入凭据。`verify-migration.mjs` 重放原始转换和这些调整，验证现有正文、元信息与资源摘要；额外未记录的正文编辑会被指出。日常写作后的验收使用 `make check` 和 `make build`，无需每次重新对照旧文。

后续按作者要求删除了《Notes of Mathematics》（`notes`）和《Mikhail Gromov: Metric Everywhere》（`mikhail-gromov-metric-everywhere`）的正文和专属封面，原迁移清单继续作为历史记录保留。主动删除项记在 `config/deleted-posts.json`；日常构建确认这些页面已移除，并继续核对其余 19 个旧网址。

随后作者又删除《Markdown语法测试和简要说明》（`test`）正文，其图片保留、由美术任务处理。现保留 18 个旧网址（17 篇文章及关于页旧地址）；公式渲染测试迁到 `tools/fixtures/`，不再依赖已删文章。

`metrics-everywhere.pdf` 也已按作者要求移除，《2021年行将结束时的一点无病呻吟》里原有的译稿链接改为共用珂莱塔占位图。下载清单与迁移工具同步调整，重新导入时不再下载或发布这份 PDF。

旧站 `static/404.html` 按作者要求不迁入，改为共用小珂占位图的 404 页面。旧头像移至素材归档，未引用图片中的三份重复文件合并到相同内容的现有文件，所有映射保留在调整记录中。

只在新的空源码副本中重新执行导入时：

```sh
bash tools/env.sh run python tools/fetch-gridea-assets.py
bash tools/env.sh run node tools/migrate-gridea.mjs /path/to/Gridea
```

首次取回外链附件需要联网，按 `config/gridea-assets.json` 校验下载内容。导入先准备和校验全部内容，再写入；相同文件可重复执行，已有不同内容时停止，防止覆盖后续编辑。导入不读取旧设置或凭证。

当前变更只在源码工作区，尚未推送这批迁移内容或切换 GitHub Pages。
