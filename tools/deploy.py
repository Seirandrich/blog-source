"""Publish a checked static build to the separate Pages repository.

The command-line publisher runs only in this repository's main-branch Actions
workflow. --check and the local Git integration tests never contact GitHub.
"""

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_REPOSITORY = "Seirandrich/blog-source"
SOURCE_URL = f"https://github.com/{SOURCE_REPOSITORY}.git"
TARGET_URL = "git@github.com:Seirandrich/Seirandrich.github.io.git"
BRANCH = "gh-pages"


class DeployError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise DeployError(message)


def git(directory, *args, env=None, check=True):
    result = subprocess.run(
        ["git", "-C", str(directory), *args], env=env,
        capture_output=True, text=True, timeout=300,
    )
    if check and result.returncode:
        raise DeployError(f"git {args[0]} 失败：{result.stderr.strip()}")
    return result


def remote_head(directory, url, branch, env):
    lines = git(directory, "ls-remote", "--heads", url, f"refs/heads/{branch}", env=env).stdout.splitlines()
    require(len(lines) <= 1, "远端分支结果不唯一，停止发布。")
    return lines[0].split()[0] if lines else None


def check_dist(dist):
    require(dist.is_dir() and not dist.is_symlink(), "缺少正式 dist/，请先运行 make build。")
    forbidden = {".git", ".github", ".tools", ".venv", ".work", ".cache", "node_modules"}
    count = 0
    for entry in dist.rglob("*"):
        relative = entry.relative_to(dist)
        require(not entry.is_symlink(), f"发布目录不能包含符号链接：{relative}")
        require(entry.is_file() or entry.is_dir(), f"发布目录含特殊文件：{relative}")
        require(not any(part.lower() in forbidden or part.lower().startswith(".env") for part in relative.parts),
                f"发布目录混入源码、凭证或运行目录：{relative}")
        count += entry.is_file()
    for name in ("index.html", "404.html", ".nojekyll"):
        require((dist / name).is_file(), f"正式构建缺少 {name}，停止发布。")
    require((dist / "index.html").stat().st_size > 0, "首页为空，停止发布。")
    return count


def publish(source, dist, source_url, target_url, source_sha, *, env=None):
    """Use local bare remotes in tests; production URLs are fixed by main()."""
    env = dict(os.environ if env is None else env)
    env.pop("PAGES_DEPLOY_KEY", None)
    env["GIT_TERMINAL_PROMPT"] = "0"
    require(re.fullmatch(r"[0-9a-f]{40}", source_sha), "源码提交编号无效。")
    require(git(source, "rev-parse", "HEAD", env=env).stdout.strip() == source_sha,
            "工作区版本与待发布提交不一致。")
    require(not git(source, "status", "--porcelain", "--untracked-files=all", env=env).stdout,
            "源码存在未提交变更，停止发布。")
    check_dist(dist)
    if remote_head(source, source_url, "main", env) != source_sha:
        return "skipped", "当前 main 已变化，跳过旧任务。"

    with tempfile.TemporaryDirectory(prefix="blog-pages-") as temporary:
        target = Path(temporary)
        git(target, "init", "--quiet", env=env)
        git(target, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}", env=env)
        git(target, "remote", "add", "origin", target_url, env=env)
        if remote_head(target, target_url, BRANCH, env):
            git(target, "fetch", "--quiet", "--depth=1", "origin", f"refs/heads/{BRANCH}", env=env)
            git(target, "checkout", "--quiet", "-B", BRANCH, "FETCH_HEAD", env=env)
            message = git(target, "log", "-1", "--format=%B", env=env).stdout
            previous = re.search(r"^Source-Commit: ([0-9a-f]{40})$", message, re.MULTILINE)
            require(previous and f"Source-Repository: {SOURCE_REPOSITORY}" in message,
                    "gh-pages 已有内容但缺少有效源码版本记录，请先核对发布分支。")
            require(git(source, "merge-base", "--is-ancestor", previous[1], source_sha, env=env, check=False).returncode == 0,
                    "待发布源码早于现有版本或不属于同一历史；回退请在 main 使用 git revert。")

        # Only this disposable checkout is cleared. Its .git and every other
        # remote branch (including the existing master) remain intact.
        for entry in target.iterdir():
            if entry.name == ".git":
                continue
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        for entry in dist.iterdir():
            destination = target / entry.name
            if entry.is_dir():
                shutil.copytree(entry, destination)
            else:
                shutil.copy2(entry, destination)

        git(target, "add", "--all", "--force", env=env)
        difference = git(target, "diff", "--cached", "--quiet", env=env, check=False).returncode
        require(difference in (0, 1), "无法比较发布内容。")
        if difference == 0:
            return "unchanged", "构建产物与 gh-pages 一致，无需新增发布提交。"
        git(target, "-c", "user.name=blog-source deploy", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m",
            f"Deploy blog-source@{source_sha[:12]}\n\nSource-Repository: {SOURCE_REPOSITORY}\nSource-Commit: {source_sha}", env=env)
        # Check again after transferring files; rerunning an old workflow must
        # not overwrite a more recent source version. Never force-push.
        if remote_head(source, source_url, "main", env) != source_sha:
            return "skipped", "准备发布期间 main 已变化，跳过旧任务。"
        git(target, "push", "origin", f"HEAD:refs/heads/{BRANCH}", env=env)
        return "published", f"已更新 gh-pages，源码版本 {source_sha}；Pages 部署状态请在发布仓库检查。"


def check_workflow(env):
    require(env.get("GITHUB_ACTIONS") == "true"
            and env.get("GITHUB_REPOSITORY") == SOURCE_REPOSITORY
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_EVENT_NAME") in {"push", "workflow_dispatch"},
            "发布入口是 blog-source 的 main 分支 Actions；本地只使用 --check 或 make deploy-test。")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="只检查本地 dist/，不联网、不发布")
    args = cli.parse_args()
    if args.check:
        print(f"发布目录检查通过：{check_dist(ROOT / 'dist')} 个文件。")
        return

    check_workflow(os.environ)
    secret = os.environ.pop("PAGES_DEPLOY_KEY", "").strip()
    require(secret, "缺少 Actions Secret PAGES_DEPLOY_KEY，请按 docs/deploy.md 配置。")
    with tempfile.TemporaryDirectory(prefix="blog-pages-key-") as temporary:
        key = Path(temporary) / "deploy-key"
        key.touch(mode=0o600)
        key.write_text(secret + "\n", encoding="utf-8")
        env = dict(os.environ)
        env["GIT_SSH_COMMAND"] = shlex.join([
            "ssh", "-F", "/dev/null", "-i", str(key),
            "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
            "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlgorithms=ssh-ed25519",
            "-o", f"UserKnownHostsFile={ROOT / 'config/github-known-hosts'}",
        ])
        status, message = publish(ROOT, ROOT / "dist", SOURCE_URL, TARGET_URL, os.environ.get("GITHUB_SHA", ""), env=env)
    print(message)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as output:
            output.write(f"\n发布结果：{status}\n\n{message}\n")


if __name__ == "__main__":
    try:
        main()
    except (DeployError, OSError, subprocess.TimeoutExpired) as error:
        print(f"发布失败：{error}", file=sys.stderr)
        sys.exit(1)
