# 页面字体

- `HarmonyOS_Sans_SC_Medium.ttf`：鸿蒙黑体简体 Medium，原生字重 500、内部版本 1.0；来自 OpenHarmony 官方资源仓库。用于首页文章预览标题及文章详情主标题的汉字，英文、数字、标点仍走原字体。保留完整原始 TTF，不裁字、不转换、不依赖系统安装。原始许可保存在 `HarmonyOS-Sans-LICENSE.txt`，发布副本位于 `site/public/fonts/`。它使用独立的 HarmonyOS Sans 字体许可，不属于 OFL。
- `TrajanPro-Regular.ttf`：作者提供的 Trajan Pro Regular 原始字体，用于页眉的单行 `DuckNest` 字标。实际文件把小写字母显示为小型大写，D、N 保持较高；品牌字符串不作大小写转换。
- `TrajanPro-Bold.otf`：作者提供的 Bold 原始字体，作为字重对照素材保存，当前页面不引用、不发布。
- `Gotham Medium.otf`：作者提供的本地文件，内部名称为 Gotham Medium / Gotham-Medium。用于导航和页脚中的英文，以 CSS 500 字重使用；原文件保持不变。大号 DuckNest 字标和 Eora 日期分别使用上述 Trajan 与下述 EB Garamond。
- `source-sans-3.woff2`：Source Sans 3 可变字体（200–900），用于文章正文、摘要、标题、标签及其他阅读内容的英文。来自 Adobe 官方仓库，取正常字宽和舒适的阅读风格，不是《死亡搁浅》的原版字体。
- `eb-garamond.ttf`：EB Garamond 可变字体，用于右侧 Eora 日期；当前显示使用常规字重。
- `rajdhani-regular.ttf`、`rajdhani-semibold.ttf`、`barlow-condensed-semibold.ttf`：之前试用的字标和界面字体，保留为设计源素材，当前页面不引用、不发布这些字体文件。
- Source Sans 3 取自 Adobe 官方仓库，EB Garamond、Rajdhani、Barlow Condensed 取自 Google Fonts 仓库；这些字体保留完整原始文件和对应的 OFL 许可。作者提供的 Trajan 和 Gotham Medium 不属于上述 OFL 字体，来源记录为作者提供，不将官网参考链接当作这些文件的下载来源。所有文件的来源与 Git blob 标识保存在 `config/fonts.json`。

实际使用的字体由页面和 CSS 的相对路径导入，构建后随静态网站发布，不调用在线字体 API。上述 OFL 许可证同时放在 `site/public/fonts/`，随发布产物提供。中文正文采用系统字体。字标参考与选型见 [字体记录](../../docs/wordmark-fonts.md)。
