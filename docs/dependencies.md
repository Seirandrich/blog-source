# 依赖维护

直接依赖使用精确版本，传递依赖由 `package-lock.json` 固定。安装锁定版本使用 `make deps`；主动调整 `package.json` 后使用 `bash tools/env.sh run npm install` 更新锁文件。

迁移工具直接使用 `sharp`、`yaml` 与 `satteri`，因此显式声明它们；Markdown 编译显式使用 `@astrojs/markdown-satteri`，不依赖 Astro 偶然安装的传递依赖。KaTeX 0.19.1 用于构建时的公式排版，发布文件仅包含生成的公式 HTML、CSS 与字体，不加载 KaTeX 的浏览器运行脚本。

## css-what 的临时版本覆盖

2026-12-12 的初次审计报告中，Astro 7.5.1 → SVGO 4.1.0 → css-select 6.0.0 / css-what 7.0.0 形成了 4 项 moderate 提示。根因是 css-what 的三个公告：

- [GHSA-4x64-245j-54h4](https://github.com/advisories/GHSA-4x64-245j-54h4)：选择器名称的结构字符转义问题。
- [GHSA-2xp8-p559-r942](https://github.com/advisories/GHSA-2xp8-p559-r942)：深层选择器解析造成栈溢出。
- [GHSA-9j36-46c5-8qff](https://github.com/advisories/GHSA-9j36-46c5-8qff)：深层选择器序列化造成栈溢出。

三个问题均在 [css-what 8.1.0](https://github.com/fb55/css-what/releases/tag/v8.1.0) 修复。SVGO 4.1.0 尚声明依赖 css-what 7.x，因此使用项目级 `overrides` 定向固定到 8.1.0。保留 Astro 7.5.1；npm 建议的强制修复会降到 Astro 5.15.9。

css-what 8.x 改成只提供 ESM。项目固定 Node.js 24.24.0，并通过 `tools/check-svg.mjs` 检查 SVGO、css-select 的模块加载、实际 SVG 样式处理和三项漏洞的回归场景。

更新相关依赖时：

1. 检查 SVGO / css-select 是否已经声明使用修复后的 css-what；满足时优先移除这条临时覆盖，同时更新相关检查。
2. 运行 `bash tools/env.sh run npm install`，检查锁文件变化。
3. 运行 `make smoke`、`make build` 和 `make audit`。
4. 将依赖配置和锁文件一起提交。

`make audit` 只读取 npm 公告，不自动修改依赖。存在漏洞或查询失败时返回非零状态。报告保存在 `.work/npm-audit.json`，记录查询时间和锁文件 SHA-256，以便判断报告是否对应当前依赖。报告是临时产物，不提交 Git。

2026-12-12 的修复验证：系统 Terminal 的安装审计显示 0 项漏洞；SVG 回归、Markdown 图片样例、正式构建及资源检查通过。还在独立临时目录中使用缓存执行 `npm ci --offline --no-audit`，并重新完成 SVG 检查和正式构建，确认锁文件可复现当前依赖。临时目录复用了已安装的 Node.js 和 Python 运行时，没有使用 Gridea。

## fsevents 的安装脚本

Vite 在 macOS 上可选安装 `fsevents@2.3.3`。这份包已经包含 `fsevents.node`，本机已验证该预编译模块可加载，不需要在旧版 macOS 上额外编译。

项目通过 npm 的 `allowScripts` 字段记录 `fsevents: false`，跳过它的安装脚本。这会保留包和预编译模块，并消除未审阅脚本提示。以后如果需要改变此策略，先检查新版本的脚本与预编译支持情况，再更新配置。
