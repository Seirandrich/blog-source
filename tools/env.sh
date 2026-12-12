#!/bin/bash
# Compatible with the Bash 3.2 shipped with macOS. Invoke through Make or bash.
set -euo pipefail

BLOG_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
BLOG_TOOLS="$BLOG_ROOT/.tools"
NODE_VERSION="$(cat "$BLOG_ROOT/.node-version")"
PYTHON_VERSION="$(cat "$BLOG_ROOT/.python-version")"
UV_VERSION="$(cat "$BLOG_ROOT/.uv-version")"

fail() { printf '错误：%s\n' "$*" >&2; exit 1; }

configure_environment() {
    export PATH="$BLOG_ROOT/.venv/bin:$BLOG_TOOLS/node/bin:$BLOG_TOOLS/uv:$PATH"
    export UV_CACHE_DIR="$BLOG_ROOT/.cache/uv"
    export UV_PYTHON_INSTALL_DIR="$BLOG_TOOLS/python"
    export UV_PYTHON_BIN_DIR="$BLOG_TOOLS/python-bin"
    export UV_TOOL_DIR="$BLOG_TOOLS/python-tools"
    export UV_TOOL_BIN_DIR="$BLOG_TOOLS/python-tools-bin"
    export UV_PYTHON_PREFERENCE=only-managed
    export UV_NO_MODIFY_PATH=1
    export npm_config_cache="$BLOG_ROOT/.cache/npm"
    export npm_config_update_notifier=false
    export ASTRO_TELEMETRY_DISABLED=1
}

check_platform() {
    [ "$(uname -s)" = Darwin ] || fail '当前安装脚本适用于 macOS。'
    local os_version os_major os_minor
    os_version="$(sw_vers -productVersion)"
    os_major="${os_version%%.*}"
    os_minor="${os_version#*.}"
    os_minor="${os_minor%%.*}"
    if [ "$os_major" -lt 13 ] || { [ "$os_major" -eq 13 ] && [ "$os_minor" -lt 5 ]; }; then
        fail "Node.js 24 需要 macOS 13.5 或更高版本，当前为 $os_version。"
    fi
    case "$(uname -m)" in
        x86_64) NODE_ARCH=x64; UV_ARCH=x86_64 ;;
        arm64) NODE_ARCH=arm64; UV_ARCH=aarch64 ;;
        *) fail '暂不支持此处理器架构。' ;;
    esac
    printf 'macOS %s / %s\n' "$os_version" "$(uname -m)"
}

download_verified() {
    local url="$1" key="$2" destination="$3" expected actual
    expected="$(awk -v key="$key" '$2 == key { print $1 }' "$BLOG_ROOT/tools/checksums.txt")"
    [[ "$expected" =~ ^[0-9a-f]{64}$ ]] || fail "缺少唯一有效的 SHA-256：$key"
    printf '下载 %s\n' "$key"
    if ! curl --fail --location --silent --show-error --proto '=https' --proto-redir '=https' \
        --connect-timeout 15 --max-time 600 --retry 2 --output "$destination" "$url"; then
        fail '下载失败。请检查系统 Terminal 的网络、DNS 或代理，然后重新运行 make setup。'
    fi
    actual="$(shasum -a 256 "$destination" | awk '{ print $1 }')"
    [ "$actual" = "$expected" ] || fail "SHA-256 校验失败，未执行或解压：$key"
}

set_link() {
    local target="$1" link="$2"
    if [ -e "$link" ] && [ ! -L "$link" ]; then
        fail "$link 已存在且不是符号链接；请检查该目录后重试。"
    fi
    ln -sfn "$target" "$link"
}

setup() {
    check_platform
    local command_name
    for command_name in curl tar shasum awk mktemp; do
        command -v "$command_name" >/dev/null || fail "缺少系统命令：$command_name"
    done
    mkdir -p "$BLOG_TOOLS"
    BLOG_DOWNLOAD_DIR="$(mktemp -d "$BLOG_TOOLS/.download.XXXXXX")"
    trap 'rm -rf -- "$BLOG_DOWNLOAD_DIR"' EXIT

    local node_name node_dir uv_name uv_dir archive
    node_name="node-v$NODE_VERSION-darwin-$NODE_ARCH"
    node_dir="$BLOG_TOOLS/$node_name"
    if [ ! -d "$node_dir" ]; then
        archive="$node_name.tar.gz"
        download_verified "https://nodejs.org/dist/v$NODE_VERSION/$archive" \
            "$archive" "$BLOG_DOWNLOAD_DIR/$archive"
        tar -xzf "$BLOG_DOWNLOAD_DIR/$archive" -C "$BLOG_DOWNLOAD_DIR"
        [ "$("$BLOG_DOWNLOAD_DIR/$node_name/bin/node" --version)" = "v$NODE_VERSION" ] \
            || fail '下载的 Node.js 无法运行或版本不一致。'
        mv "$BLOG_DOWNLOAD_DIR/$node_name" "$node_dir"
    fi
    [ -x "$node_dir/bin/node" ] || fail "Node.js 安装不完整：$node_dir"
    [ "$("$node_dir/bin/node" --version)" = "v$NODE_VERSION" ] || fail 'Node.js 版本不一致。'
    set_link "$node_name" "$BLOG_TOOLS/node"

    uv_name="uv-$UV_ARCH-apple-darwin"
    uv_dir="$BLOG_TOOLS/uv-$UV_VERSION-$UV_ARCH"
    if [ ! -d "$uv_dir" ]; then
        archive="$uv_name.tar.gz"
        download_verified "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$archive" \
            "uv-$UV_VERSION/$archive" "$BLOG_DOWNLOAD_DIR/$archive"
        tar -xzf "$BLOG_DOWNLOAD_DIR/$archive" -C "$BLOG_DOWNLOAD_DIR"
        [ "$("$BLOG_DOWNLOAD_DIR/$uv_name/uv" --version | awk '{ print $2 }')" = "$UV_VERSION" ] \
            || fail '下载的 uv 无法运行或版本不一致。'
        mv "$BLOG_DOWNLOAD_DIR/$uv_name" "$uv_dir"
    fi
    [ -x "$uv_dir/uv" ] || fail "uv 安装不完整：$uv_dir"
    [ "$("$uv_dir/uv" --version | awk '{ print $2 }')" = "$UV_VERSION" ] || fail 'uv 版本不一致。'
    set_link "$(basename "$uv_dir")" "$BLOG_TOOLS/uv"

    configure_environment
    printf '准备 Python %s 和项目虚拟环境\n' "$PYTHON_VERSION"
    "$BLOG_TOOLS/uv/uv" --no-config python install "$PYTHON_VERSION"
    if [ -e "$BLOG_ROOT/.venv" ] || [ -L "$BLOG_ROOT/.venv" ]; then
        [ -x "$BLOG_ROOT/.venv/bin/python" ] || fail '.venv 已存在但不可用，请检查后重试。'
        [ "$("$BLOG_ROOT/.venv/bin/python" -c 'import platform; print(platform.python_version())')" = "$PYTHON_VERSION" ] \
            || fail '.venv 的 Python 版本不匹配；请先备份并移走旧虚拟环境，再运行 make setup。'
    else
        "$BLOG_TOOLS/uv/uv" --no-config venv --python "$PYTHON_VERSION" "$BLOG_ROOT/.venv"
    fi
    doctor
}

doctor() {
    configure_environment
    local errors=0 actual
    printf '项目：%s\n' "$BLOG_ROOT"
    if [ -x "$BLOG_TOOLS/node/bin/node" ]; then
        actual="$("$BLOG_TOOLS/node/bin/node" --version)"
        printf 'Node.js: %s（目标 v%s）\n' "$actual" "$NODE_VERSION"
        [ "$actual" = "v$NODE_VERSION" ] || errors=$((errors + 1))
        if [ -x "$BLOG_TOOLS/node/bin/npm" ]; then
            printf 'npm: '
            "$BLOG_TOOLS/node/bin/npm" --version || errors=$((errors + 1))
        else
            printf 'npm: 未安装\n'; errors=$((errors + 1))
        fi
        "$BLOG_TOOLS/node/bin/node" --input-type=module -e \
            'import { createHash } from "node:crypto"; createHash("sha256").update("blog").digest("hex"); console.log("Node.js ESM / crypto: OK");' \
            || errors=$((errors + 1))
    else
        printf 'Node.js/npm: 未安装\n'; errors=$((errors + 1))
    fi
    if [ -x "$BLOG_TOOLS/uv/uv" ]; then
        actual="$("$BLOG_TOOLS/uv/uv" --version | awk '{ print $2 }')"
        printf 'uv: %s（目标 %s）\n' "$actual" "$UV_VERSION"
        [ "$actual" = "$UV_VERSION" ] || errors=$((errors + 1))
    else
        printf 'uv: 未安装\n'; errors=$((errors + 1))
    fi
    if [ -x "$BLOG_ROOT/.venv/bin/python" ]; then
        actual="$("$BLOG_ROOT/.venv/bin/python" -c 'import platform; print(platform.python_version())')"
        printf 'Python: %s（目标 %s）\n' "$actual" "$PYTHON_VERSION"
        [ "$actual" = "$PYTHON_VERSION" ] || errors=$((errors + 1))
        "$BLOG_ROOT/.venv/bin/python" -c \
            'import json, ssl, sqlite3; ssl.create_default_context(); assert sqlite3.connect(":memory:").execute("select 1").fetchone() == (1,); print("Python SSL / JSON / SQLite: OK")' \
            || errors=$((errors + 1))
    else
        printf 'Python 项目环境: 未安装\n'; errors=$((errors + 1))
    fi
    if [ "$errors" -gt 0 ]; then
        printf '环境尚未就绪，请运行 make setup。\n' >&2
        return 1
    fi
    printf '环境检查通过。使用 make shell 进入项目命令环境。\n'
}

cd "$BLOG_ROOT"
case "${1:-doctor}" in
    setup) setup ;;
    doctor) doctor ;;
    run)
        shift
        [ "$#" -gt 0 ] || fail '用法：bash tools/env.sh run <命令> [参数]'
        [ -x "$BLOG_TOOLS/node/bin/node" ] && [ -x "$BLOG_ROOT/.venv/bin/python" ] \
            || fail '请先运行 make setup。'
        configure_environment
        exec "$@"
        ;;
    *) fail '支持的命令：setup、doctor、run' ;;
esac
