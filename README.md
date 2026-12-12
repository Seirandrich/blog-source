# blog-source

博客源码仓库。当前包含本地工具环境和最小 Astro 网站，用于验证 Markdown、同目录图片与静态构建。旧文章迁移、Bangumi 同步和正式页面设计将在此基础上继续。

## 本地环境：无需 Homebrew

支持 macOS 13.5 及以上的 Intel 和 Apple Silicon。安装官方预编译的 Node.js，以及 Astral 发布的 uv；由固定版本的 uv 安装独立 Python。全部安装到当前项目目录，无需 sudo，不修改系统 Python 或 shell 配置。

| 工具 | 固定版本 | 用途 |
| --- | --- | --- |
| Node.js | 24.24.0 LTS | 后续运行 Astro、构建静态网站 |
| npm | 随 Node.js 安装包提供 | 安装网站依赖 |
| uv | 0.13.14 | 下载、管理独立 Python |
| Python | 3.13.18 | 后续迁移和 Bangumi 同步 |
| Astro | 7.5.1 | 静态网页生成器 |

版本分别保存在 `.node-version`、`.uv-version`、`.python-version`。Node.js、uv 的下载包在解压及运行前使用 `tools/checksums.txt` 中的 SHA-256 校验；Python 下载信息和校验值由固定版本的 uv 提供。

首次在另一台 Mac 使用时，在系统 Terminal 中执行：

```sh
git clone https://github.com/Seirandrich/blog-source.git
cd blog-source
make setup
```

已经有本地仓库时，进入仓库后直接运行 `make setup`。成功后会自动检查 Node.js/npm、Python 的 SSL 和 SQLite 模块。重复运行会复用已经安装的匹配版本；下载失败后也可以重新运行。只在最终显示“环境检查通过”时视为安装完成。

安装后的常用命令：

```sh
make doctor
make shell
# 现在可以直接运行 node、npm、python、uv
node --version
python --version
exit
```

也可以不进入子终端，直接执行：

```sh
bash tools/env.sh run node --version
bash tools/env.sh run python --version
```

`make shell` 仅为当前项目临时设置 PATH；退出后恢复原终端环境。首次安装需要访问 `nodejs.org`、GitHub 及其下载域名；后续安装 Astro 依赖需要访问 `registry.npmjs.org`。

## 安装网站依赖和本地预览

```sh
make deps
make smoke
make build
make preview
```

浏览器打开终端提示的地址，默认是 <http://127.0.0.1:4321/>。修改 Markdown 后预览自动更新，按 Ctrl-C 停止。

开发服务器会忽略工具、Python 环境和缓存目录，避免监听大量与写作无关的文件。

| 命令 | 行为 |
| --- | --- |
| `make deps` | 首次安装并生成 `package-lock.json`；之后用 `npm ci` 按锁文件安装 |
| `make preview` | 开发预览，显示草稿 |
| `make check` | 检查 Astro 和 TypeScript |
| `make smoke` | 验证 SVG 依赖兼容性，并把含草稿的网站构建到 `.work/preview-dist/`，检查 Markdown、图片和资源 |
| `make build` | 把正式网站构建到 `dist/`，过滤草稿并检查本地资源 |
| `make serve` | 预览已构建的正式网站 |
| `make audit` | 保存带时间和锁文件摘要的审计报告；有漏洞或查询失败时返回非零状态 |

`package.json` 固定直接依赖版本，首次安装生成的 `package-lock.json` 也应提交 Git。普通构建和检查不拉取 Bangumi 数据。

如果安装输出漏洞数量，先运行 `make audit` 取得具体依赖、影响范围和修复版本。不要直接运行 `npm audit fix --force`；它可能跳过现有版本约束并引入不兼容升级。

当前为修复 css-what 公告而设置了精确版本覆盖，并明确跳过 fsevents 的安装脚本，使用包内的 macOS 预编译模块。原因、兼容性检查与维护方式见[依赖维护](docs/dependencies.md)。

## 内容与代码

| 路径 | 内容 |
| --- | --- |
| `content/posts/<目录>/index.md` | 文章及其元信息，图片同目录或放子目录 |
| `site/` | Astro 页面、组件、内容规则和样式 |
| `tools/` | 环境安装和静态产物检查 |
| `astro.config.mjs` | 源码位置、输出位置和站点 URL |

`content/posts/local-preview/index.md` 是测试草稿，图片复制自旧站的 `post-images/1650380801753.png`。打开它可以验证 Typora 的图片显示；本地预览中可以比较首页和 `/post/local-preview/` 的全文。其 `draft: true` 会使正式构建过滤掉它。测试草稿仍会随公开源码仓库公开，不能用来保存私密内容。

当前内容规则支持 `slug`、固定 `date`、可选 `title`、`tags`、`bgm` 和 `draft`。省略 `title` 时，页面使用正文第一个一级标题。文章目录名与 URL 分离，URL 使用 `slug`。新建文章工具、封面处理和两类索引页面尚待加入。

完整的数据归属、栏目与迁移约定见[架构说明](docs/architecture.md)。

## 文件和 Git

安装脚本、校验值、版本文件和说明纳入 Git。以下内容可重建，已加入 `.gitignore`：

- `.tools/`：Node.js、uv、Python 运行时。
- `.venv/`：项目 Python 虚拟环境。
- `.cache/`：npm 和 uv 缓存。
- `node_modules/`、`.astro/`、`dist/`、`.work/`：后续依赖与构建产物。

换电脑后重新执行 `make setup`。虚拟环境包含本机路径，不应通过 Qsync 或其他同步服务在多台机器之间复用；每台机器独立克隆 Git 仓库更合适。移动工作目录后也应重新创建本地环境。

`make sync` 将随 Bangumi 同步工具加入。

## 下载遇到问题

如果报 `Could not resolve host`，表示执行该命令的环境不能解析下载域名，不能据此认定 macOS 不兼容。先在系统 Terminal 运行 `make setup`；如果仍失败，检查本机网络或已有代理设置后重试。不要关闭 HTTPS 证书检查，也不需要重新登录 GitHub 来下载公开工具。

2026-12-12 已在 macOS 14.2.1 / Intel 上通过 Node.js/npm、uv、Python SSL 和 SQLite 的本地运行检查，网站依赖已安装并生成锁文件。`make smoke` 和 `make build` 均已通过，验证了中文及空格图片路径、首页和详情页资源一致性，以及正式构建过滤草稿。

用户已确认系统 Terminal 中的本地预览显示正常。如果自动执行环境出现 DNS 错误或监听端口的 `EPERM`，请改在系统 Terminal 执行联网命令及 `make preview`；这些限制与 macOS 或 Astro 的兼容性无关。

自动执行环境的文件监听检查返回过 `EMFILE`，因此这里未再次验证热更新；实际写作时以系统 Terminal 中的预览为准。

## 上游依据

- [Node.js 24 平台要求](https://github.com/nodejs/node/blob/v24.x/BUILDING.md)
- [Node.js 24.24.0 发布与校验值](https://nodejs.org/en/blog/release/v24.24.0/)
- [uv 0.13.14 发布](https://github.com/astral-sh/uv/releases/tag/0.13.14)
- [uv 管理 Python](https://docs.astral.sh/uv/guides/install-python/)
