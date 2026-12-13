# 共用素材

文章独有的图片与该文的 `index.md` 放在一起；跨文章使用的素材在这里保存一份。以下小珂图片与徽章原图均由用户提供，整理时未改变图片内容。

| 文件 | 用途 |
| --- | --- |
| `shared/cute-carlotta-placeholder.jpg` | 缺图或已移除附件的共用占位，原文件 `cuteCarlottaPlaceHolder.jpg`，478 × 474，20,266 字节 |
| `shared/montelliNewWave-transparent.png` | 404 页面标题下的珂莱塔图片，透明背景，328 × 330，97,363 字节 |
| `branding/ishida-mitsunari-emblem.jpg` | 页眉 logo 与浏览器 favicon 的原始素材，原文件 `emblem.jpg`，368 × 367，18,990 字节；页眉采用菱形徽章 |
| `backgrounds/` | 东域原始地图参考、用户选定的第一版等高线背景、生成提示词及无损 WebP 发布图；详见 [背景说明](backgrounds/README.md) |
| `fonts/` | 自托管英文字体及许可；详见 [字体说明](fonts/README.md) |

Logo 已采用菱形方案，通过 [SiteLogo.astro](../site/components/SiteLogo.astro) 用于全站页眉：桌面外框 80 px、手机 46 px，420 px 及以下的窄屏为 36 px；图像以外框的 76% 正向居中，深蓝底补齐菱形边缘。轮廓由 CSS 控制，原始 JPG 保留完整内容。选型用的临时对比页已清理，后续调整以组件和原图为准。

浏览器标签页图标使用同一张原图，保留完整的深蓝底白色纹章。源码文件为 `site/public/favicon.ico`，包含 16、32、48、64、128、256 px 六个尺寸，随 Git 保存；构建时由 Astro 原样复制到 `dist/favicon.ico`。全站在 [Base.astro](../site/layouts/Base.astro) 中引用，并附带版本参数以更新旧图标缓存。需要重新转换时，运行 `bash tools/env.sh run node tools/generate-favicon.mjs`；使用现有的锁定依赖，无需联网。

在 `content/posts/<文章目录>/index.md` 中引用占位图：

```md
![原配图缺失，图片已被珂莱塔击碎](../../../media/shared/cute-carlotta-placeholder.jpg)
```

这是相对于 Markdown 的普通图片路径，Typora 和构建器均可读取。同一张占位图在多处出现时共用生成资源。也可以保留原图片引用：不存在或大小写不匹配的本地图片会在编译时自动回退到此图，build／preview／serve 启动时在终端提示引用文件和原路径，不再因缺图报错。源文档不会被改写，补回图片后自动恢复。

404 页面依次显示「404」、透明背景的珂莱塔图片、「页面已被珂莱塔炸毁」、小珂占位图及返回首页链接。
