"""Clean local generated files without interrupting an existing Astro preview."""

import argparse
import json
import os
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
GENERATED = (".work", ".cache", ".astro", "dist", "node_modules/.vite", "node_modules/.vite-temp")
SOURCE_DIRECTORIES = ("content", "media", "site", "tools", "docs", "config", "data", "schemas")


def preview_running(root, command):
    """A stale PID is removable; uncertain process state must keep preview files."""
    lock = root / ".astro" / f"{command}.json"
    if (root / ".astro").is_symlink() or lock.is_symlink():
        return True
    try:
        data = json.loads(lock.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True
    pid = data.get("pid") if isinstance(data, dict) else None
    if type(pid) is not int or pid <= 0:
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (OSError, OverflowError):
        return True
    return True


def has_link_parent(root, path):
    parent = root
    for part in path.relative_to(root).parts[:-1]:
        parent /= part
        if parent.is_symlink():
            return True
    return False


def generated_targets(root, path, preserved):
    if path in preserved or has_link_parent(root, path):
        return
    if any(path in keep.parents for keep in preserved):
        if path.is_dir() and not path.is_symlink():
            for child in sorted(path.iterdir()):
                yield from generated_targets(root, child, preserved)
    elif path.exists() or path.is_symlink():
        yield path


def metadata_targets(root):
    # Restrict the walk to source directories and never follow directory links.
    for current, directories, files in os.walk(root, followlinks=False):
        directory = Path(current)
        if "__pycache__" in directories:
            yield directory / "__pycache__"
        directories[:] = [name for name in directories
                          if name != "__pycache__"
                          and not (directory / name).is_symlink()
                          and (directory != root or name in SOURCE_DIRECTORIES)]
        if ".DS_Store" in files:
            yield directory / ".DS_Store"
        for name in files:
            if name.endswith((".pyc", ".pyo")):
                yield directory / name


def clean(root=ROOT, *, dry_run=False):
    root = Path(root).resolve()
    dev = preview_running(root, "dev")
    preview = preview_running(root, "preview")
    preserved = set()
    if dev or preview:
        preserved.update(root / name for name in (
            ".astro", ".cache/astro", ".cache/astro-preview",
            "node_modules/.vite", "node_modules/.vite-temp",
        ))
        print("检测到运行中或状态不明的预览；保留 Astro / Vite 缓存，停止预览后可再次清理。")
    if preview:
        preserved.update((root / "dist", root / ".work/preview-dist"))
        print("保留静态预览使用的 dist/ 和 .work/preview-dist/。")

    targets = [path for name in GENERATED
               for path in generated_targets(root, root / name, preserved)]
    targets.extend(metadata_targets(root))
    empty_directories = [path for path in sorted(root.glob("library-read-*"))
                         if path.is_dir() and not path.is_symlink() and not any(path.iterdir())]
    targets.extend(empty_directories)
    for path in targets:
        relative = path.relative_to(root)
        if not dry_run:
            if path in empty_directories:
                path.rmdir()
            elif path.is_symlink() or path.is_file():
                path.unlink()
            else:
                shutil.rmtree(path)
        print(f"{'将清理' if dry_run else '已清理'}：{relative}")
    if not targets:
        print("没有可清理的临时文件。")
    print("仅列出清单，未删除文件。" if dry_run else "清理完成；源码、Git、运行环境和已安装依赖均保留。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="仅列出清理目标，不删除文件")
    args = parser.parse_args()
    try:
        clean(dry_run=args.dry_run)
    except OSError as error:
        parser.exit(1, f"清理失败：{error}\n")


if __name__ == "__main__":
    main()
