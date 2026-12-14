# 构建测试样例

`posts/local-preview/` 验证 Markdown 标题、行内及独立公式、中文及空格图片路径、草稿和首页摘要。仅 `make smoke` 设置 `BLOG_SMOKE_TEST=1` 时纳入文章集合；日常 `make preview` 和正式 `make build` 不加载这些样例。

图片在这里作为独立测试输入保存。该目录属于需要纳入 Git 的测试源码，不是缓存；生成的测试网站保存在 `.work/preview-dist/`，可由 `make clean` 删除。

`posts/audio-playlist/` 复用 `data/audio/` 中已有的两首歌曲，验证连续引用生成一个播放列表、空行分隔独立播放器，以及全部音频均进入静态产物。同样只在 `make smoke` 中加载，正式构建不发布此页面。
