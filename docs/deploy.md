# 发布到 GitHub Pages

`blog-source/main` 保存完整源码，`Seirandrich.github.io/gh-pages` 保存生成的网站。日常将源码提交并推送到 `main`，GitHub Actions 在 macOS 上安装固定版本的工具和锁定依赖，检查通过后更新发布仓库。

工作流与发布脚本已经保存在源码中。首次使用仍需配置发布密钥、推送完整源码，并在第一次生成 `gh-pages` 后设置 Pages 来源；本地检查通过不代表远端已经配置或网站已经发布。

## 一次性配置发布密钥

使用已登录 Seirandrich 账号、对两个仓库均有管理权限的 GitHub CLI。在 macOS 的系统 Terminal 中先检查登录状态：

```sh
gh auth status
```

尚未登录时执行 `gh auth login --hostname github.com --web`，按终端提示完成登录。然后运行下面完整的一组命令，生成专用密钥，上传公钥与加密的 Secret，结束后清除临时文件：

```sh
(
  set -eu
  BLOG_KEY_DIR=$(mktemp -d)
  trap 'rm -rf -- "$BLOG_KEY_DIR"' EXIT
  ssh-keygen -q -t ed25519 -N '' -C 'blog-source Pages deployment' -f "$BLOG_KEY_DIR/pages"
  gh repo deploy-key add "$BLOG_KEY_DIR/pages.pub" \
    --repo Seirandrich/Seirandrich.github.io \
    --title 'blog-source Actions' --allow-write
  gh secret set PAGES_DEPLOY_KEY --repo Seirandrich/blog-source < "$BLOG_KEY_DIR/pages"
)
```

公钥属于发布仓库的 **Settings → Deploy keys**，勾选 **Allow write access**；私钥属于源码仓库的 **Settings → Secrets and variables → Actions → Repository secrets**，名称必须为 `PAGES_DEPLOY_KEY`。私钥通过标准输入上传，不打印到终端、不写入源码。

GitHub CLI 不可用时，也可以在上述两个设置页面完成同样的配置。重新生成密钥时，上传配对的公钥和私钥，并在验证新密钥可用后删除旧 Deploy Key。

## 首次提交与构建

先在源码目录运行本地检查：

```sh
make check
make deploy-test
make smoke
make build
make serve
```

`make serve` 用于核对正式版本，按 Ctrl-C 结束。正式版本排除 `draft: true`；需要转正式的文章应先编辑 Markdown 的 `draft`，或显式运行 `npm run drafts:publish`。工作流不会替作者修改草稿标记或抓取 Bangumi 数据。

检查 `git status --short`，确认所有文章、图片、JSON、字体、配置和本次发布工具都纳入源码提交，包括 `.github/workflows/deploy.yml` 和 `site/public/.nojekyll`。`dist/`、运行环境、缓存和凭证由 `.gitignore` 排除。首次迁移应完整提交工作区内需要保留的变更；仅提交工作流会遗漏本地已有内容。

在确认清单后执行：

```sh
git add -A
git diff --cached --stat
git commit -m "Complete blog migration and add Pages deployment"
git push origin main
```

打开 [源码仓库 Actions](https://github.com/Seirandrich/blog-source/actions/workflows/deploy.yml)，检查 **Build and deploy blog**。构建成功后，最后一步会创建或更新发布仓库的 `gh-pages`。现有 `master` 保留。

## 首次切换 Pages 来源

确认发布仓库已经出现 `gh-pages`，再打开 [Pages 设置](https://github.com/Seirandrich/Seirandrich.github.io/settings/pages)：

| 设置项 | 值 |
| --- | --- |
| Source | Deploy from a branch |
| Branch | gh-pages |
| Folder | /(root) |

保存后，在 [发布仓库 Actions](https://github.com/Seirandrich/Seirandrich.github.io/actions) 等待 Pages 部署完成，再打开 [线上网站](https://seirandrich.github.io/)。应核对首页、文章、短评、图片、字体及 404。源码工作流成功推送与 Pages 真正上线是两个步骤。

`site/public/.nojekyll` 会随 `dist/` 发布，GitHub Pages 直接使用生成的网页及 `_astro/` 资源。

## 日常更新与重试

编辑源码并用 `make preview` 查看效果，准备发布时提交并推送到 `main`。工作流自动完成：

1. 在 `macos-15` 上执行 `make setup`、`make deps`。
2. 执行 `make bangumi-check`、`make deploy-test`、`make smoke`、`make build`。构建内部包括内容、类型、图片与资源检查。
3. 只在主仓库的 `main` 推送或手动运行时使用发布密钥，更新 `gh-pages`。Pull Request 只检查构建。

手动重试时，在源码仓库 Actions 中选择 **Build and deploy blog → Run workflow → main**。也可使用终端：

```sh
gh workflow run deploy.yml --repo Seirandrich/blog-source --ref main
```

缺少 `PAGES_DEPLOY_KEY` 会明确报错。配置好后重新运行工作流即可。构建、校验或推送失败时，现有线上版本保留；对 Pages 部署失败应查看发布仓库的日志。

## 发布与回退约定

- 仅上传正式 `dist/` 的内容。发布脚本拒绝缺少首页、404 或 `.nojekyll` 的目录，拒绝符号链接、Git 元数据、环境与凭证目录。
- 发布使用临时 checkout，替换 `gh-pages` 的旧生成文件，同时保留该分支的提交历史和其他分支。产物完全相同时不新增提交。
- 每次发布提交记录 `Source-Repository` 与 `Source-Commit`。工作流取消同分支的旧任务，脚本在准备发布前和推送前都核对远端 `main`；过期任务跳过。发布分支并发变化时普通 Git 推送会拒绝覆盖，不使用强制推送。
- 既有发布记录必须属于当前源码历史。回退使用 `git revert` 在 `main` 创建新提交，再由工作流重建；不要重跑旧工作流来覆盖新版本。
- `PAGES_DEPLOY_KEY` 只在最后的发布步骤提供，临时私钥随后清理。SSH 使用随源码保存的 `config/github-known-hosts` 校验 GitHub 主机公钥。
- `make deploy-test` 仅使用临时本地 Git 仓库，验证首次发布、历史保留、旧资源删除、无变化、旧任务、并发和失败保护；测试结束后清理。
- `bash tools/env.sh run python -B tools/deploy.py --check` 只离线检查 `dist/`；直接发布的命令行入口限定为本项目的主分支 Actions。

工作流固定 `macos-15` 平台标签；托管系统镜像由 GitHub 更新。Node.js、uv、Python、npm 包版本由现有文件锁定，`actions/checkout` 固定到 v7.0.1 的完整提交编号。Python 发布工具只使用标准库，没有新增 npm 依赖。

参考：[GitHub Pages 发布来源](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)、[Deploy Key](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys)、[GitHub SSH 主机公钥](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints)。
