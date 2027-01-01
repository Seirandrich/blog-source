SHELL := /bin/bash
.DEFAULT_GOAL := help

.PHONY: help setup doctor shell deps preview check build serve smoke audit image clean deploy-test bangumi-check bangumi-test bangumi-new bangumi-update bangumi-auth-test

help:
	@printf '%s\n' 'make image   递归扫描 content/posts，原位压缩替换超过 3 MB 的图片，保留文件名与格式'
	@printf '%s\n' 'make deploy-test  离线验证跨仓库发布；实际发布由 main 分支的 GitHub Actions 执行'
	@printf '%s\n' 'make bangumi-auth-test  验证账号并下载两张缩略图，不修改正式收藏库'
	@printf '%s\n' 'make bangumi-new    只抓取本地没有的 key；已有 JSON 与缩略图不变' 'make bangumi-update 核对当前已完成收藏并更新差异（含新增），保留本地旧收藏' '两种收藏同步模式都支持断点续传'
	@printf '%s\n' 'Bangumi 认证命令优先读取 BGM_API_KEY（兼容 BGM_API_key），两者都为空时提示隐藏输入 Token'
	@printf '%s\n' 'make bangumi-check  离线校验 Bangumi JSON 收藏库' 'make bangumi-test   离线验证同步与还原能力；临时数据库自动清理'
	@printf '%s\n' 'npm run catalog:new -- "目录标题"  新建 Markdown 目录草稿（先 make shell）'
	@printf '%s\n' 'npm run drafts:publish  将全部文稿的 draft: true 改为 false；加 -- --dry-run 只列出清单'
	@printf '%s\n' 'npm run catalog:sync -- 66789  按编号或 Bangumi 目录 URL 同步；缺少人物时提示并保存草稿，不覆盖已有文章' 'npm run bangumi:entity -- 409344 character:100656 person:1  下载作品、角色或人物资料及缩略图'
	@printf '%s\n' 'make clean   一键清理临时文件和缓存，保留源码、依赖及运行中的预览' 'make clean DRY_RUN=1  只列出清理清单，不删除文件'
	@printf '%s\n' 'make setup   下载并安装项目内的 Node.js、uv、Python' 'make doctor  检查版本和运行能力（不联网）' 'make shell   进入项目终端；exit 退出' 'make deps    安装网站依赖；首次生成锁文件，之后按锁文件安装' 'make preview 启动本地开发预览' 'make check   检查内容、图片上限、Astro 和 TypeScript' 'make build   先原位压缩 content/posts 下超过 3 MB 的图片，再检查并构建到 dist/' 'make serve   预览已经构建好的 dist/' 'make smoke   构建草稿样例并检查 Markdown 和图片' 'make audit   获取 npm 审计明细，不修改依赖' 'make image INPUT=原图 OUTPUT=输出路径  压缩到 3 MB 以内（输出不带扩展名）'

setup:
	@bash tools/env.sh setup

doctor:
	@bash tools/env.sh doctor

shell:
	@bash tools/env.sh run /bin/zsh -f

deps:
	@if [ -f package-lock.json ]; then bash tools/env.sh run npm ci; else bash tools/env.sh run npm install; fi

preview:
	@printf '%s\n' '从本地 JSON 全量重建收藏与短评，然后启动或复用开发预览。'
	@bash tools/env.sh run npm run dev

check:
	@bash tools/env.sh run npm run check

# Always run the post batch, even if the shell exports single-image options.
build: override INPUT :=
build: override OUTPUT :=
build: image
	@BLOG_PREVIEW_DRAFTS=0 bash tools/env.sh run npm run build
	@bash tools/env.sh run python tools/check-output.py dist
	@bash tools/env.sh run python -B tools/deploy.py --check

deploy-test:
	@bash tools/env.sh run python -B tools/test-deploy.py

serve:
	@BLOG_PREVIEW_DRAFTS=0 bash tools/env.sh run npm run preview

smoke:
	@bash tools/env.sh run python -B tools/test-clean.py
	@bash tools/env.sh run node tools/check-svg.mjs
	@bash tools/env.sh run node tools/test-content.mjs
	@bash tools/env.sh run node --test tools/test-image-fallback.mjs
	@bash tools/env.sh run node --test tools/test-image-batch.mjs
	@BLOG_PREVIEW_DRAFTS=1 BLOG_SMOKE_TEST=1 bash tools/env.sh run npm run build
	@bash tools/env.sh run python tools/check-output.py .work/preview-dist --sample

audit:
	@bash tools/env.sh run node tools/audit.mjs

image:
	@bash tools/env.sh run node tools/compress-image.mjs "$(INPUT)" "$(OUTPUT)"

clean:
	@bash tools/env.sh run python -B tools/clean.py $(if $(filter 1,$(DRY_RUN)),--dry-run)

bangumi-check:
	@bash tools/env.sh run python -B tools/bangumi.py check

bangumi-test:
	@bash tools/env.sh run python -B tools/test-bangumi.py
	@bash tools/env.sh run python -B tools/test-bangumi-sync.py
	@bash tools/env.sh run python -B tools/test-bangumi-auth.py
	@bash tools/env.sh run python -B tools/test-bangumi-import.py
	@bash tools/env.sh run python -B tools/test-bangumi-catalog.py
	@bash tools/env.sh run python -B tools/test-bangumi-catalog-web.py
	@bash tools/env.sh run python -B tools/test-bangumi-entities.py

bangumi-auth-test:
	@bash tools/env.sh run python -B tools/bangumi_auth.py

bangumi-new:
	@bash tools/env.sh run python -B tools/bangumi_import.py --mode new $(if $(filter 1,$(FRESH)),--fresh)

bangumi-update:
	@bash tools/env.sh run python -B tools/bangumi_import.py --mode update $(if $(filter 1,$(FRESH)),--fresh)
