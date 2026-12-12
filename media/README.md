# 共用素材

文章独有的图片与该文的 `index.md` 放在一起；跨文章使用的素材在这里保存一份。以下两个 JPG 均由用户提供，整理时未改变图片内容。

| 文件 | 用途 |
| --- | --- |
| `shared/cute-carlotta-placeholder.jpg` | 缺图或已移除附件的共用占位，原文件 `cuteCarlottaPlaceHolder.jpg`，478 × 474，20,266 字节 |
| `branding/ishida-mitsunari-emblem.jpg` | 页眉 logo 与浏览器 favicon 的原始素材，原文件 `emblem.jpg`，368 × 367，18,990 字节；页眉采用菱形徽章 |
| `legacy-unreferenced/` | 仅保留一张独立旧图及旧头像，不发布；重复图片已合并，映射见 `data/migrations/gridea-adjustments.json` |
| `backgrounds/` | 东域原始地图参考、用户选定的第一版等高线背景、生成提示词及无损 WebP 发布图；详见 [背景说明](backgrounds/README.md) |
| `fonts/` | 自托管英文字体及许可；详见 [字体说明](fonts/README.md) |

Logo 已采用菱形方案，通过 [SiteLogo.astro](../site/components/SiteLogo.astro) 用于全站页眉：桌面外框 80 px、手机 46 px，420 px 及以下的窄屏为 36 px；图像以外框的 76% 正向居中，深蓝底补齐菱形边缘。轮廓由 CSS 控制，原始 JPG 保留完整内容。选型用的临时对比页已清理，后续调整以组件和原图为准。

浏览器标签页图标使用同一张原图，保留完整的深蓝底白色纹章。源码文件为 `site/public/favicon.ico`，包含 16、32、48、64、128、256 px 六个尺寸，随 Git 保存；构建时由 Astro 原样复制到 `dist/favicon.ico`。全站在 [Base.astro](../site/layouts/Base.astro) 中引用，并附带版本参数以更新旧图标缓存。需要重新转换时，运行 `bash tools/env.sh run node tools/generate-favicon.mjs`；使用现有的锁定依赖，无需联网。替换旧 favicon 的原因及新文件 SHA-256 记录在 `data/migrations/gridea-adjustments.json`，重新转换后应核对输出的校验值。

在 `content/posts/<文章目录>/index.md` 中引用占位图：

```md
![原配图缺失，图片已被珂莱塔击碎](../../../media/shared/cute-carlotta-placeholder.jpg)
```

这是相对于 Markdown 的普通图片路径，Typora 和构建器均可读取。Astro 仅发布被引用的素材，同一张占位图在多处出现时共用生成资源。占位图用于已确认缺失的旧图或作者指定移除的附件；新文章引用了不存在的文件，检查仍会报错。

《GitS TVA-S2的一些遐想》已使用该图替换四处文字占位，原图 URL 留在紧邻的 Markdown 注释中，方便以后补回。

《2021年行将结束时的一点无病呻吟》中的译稿 PDF 已按作者要求删除，原链接位置使用同一张占位图。

404 页面同样使用小珂占位图，旧版 404 的文字和外链背景按作者要求不再迁入。
