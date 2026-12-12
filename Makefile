SHELL := /bin/bash
.DEFAULT_GOAL := help

.PHONY: help setup doctor shell deps preview check build serve smoke audit

help:
	@printf '%s\n' 'make setup   下载并安装项目内的 Node.js、uv、Python' 'make doctor  检查版本和运行能力（不联网）' 'make shell   进入项目终端；exit 退出' 'make deps    安装网站依赖；首次生成锁文件，之后按锁文件安装' 'make preview 启动本地开发预览' 'make check   检查 Astro 和 TypeScript' 'make build   检查并构建静态网站到 dist/' 'make serve   预览已经构建好的 dist/' 'make smoke   构建草稿样例并检查 Markdown 和图片' 'make audit   获取 npm 审计明细，不修改依赖'

setup:
	@bash tools/env.sh setup

doctor:
	@bash tools/env.sh doctor

shell:
	@bash tools/env.sh run /bin/zsh -f

deps:
	@if [ -f package-lock.json ]; then bash tools/env.sh run npm ci; else bash tools/env.sh run npm install; fi

preview:
	@bash tools/env.sh run npm run dev

check:
	@bash tools/env.sh run npm run check

build:
	@BLOG_PREVIEW_DRAFTS=0 bash tools/env.sh run npm run build
	@bash tools/env.sh run python tools/check-output.py dist

serve:
	@BLOG_PREVIEW_DRAFTS=0 bash tools/env.sh run npm run preview

smoke:
	@bash tools/env.sh run node tools/check-svg.mjs
	@BLOG_PREVIEW_DRAFTS=1 bash tools/env.sh run npm run build
	@bash tools/env.sh run python tools/check-output.py .work/preview-dist --sample

audit:
	@bash tools/env.sh run node tools/audit.mjs
