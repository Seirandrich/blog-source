"""Remove only rebuildable files inside this project; keep tools and dependencies."""

from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
targets = [".work", ".cache", ".astro", "dist", "node_modules/.vite", "node_modules/.vite-temp"]
for name in targets:
    target = root / name
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)
    else:
        continue
    print(f"已清理：{name}")

for directory in [root, root / "content", root / "media", root / "site", root / "tools", root / "docs", root / "config", root / "data"]:
    if not directory.exists():
        continue
    candidates = list(directory.iterdir()) if directory == root else list(directory.rglob("*"))
    for file in candidates:
        if file.name == ".DS_Store" and file.is_file():
            file.unlink()
        elif file.name == "__pycache__" and file.is_dir() and not file.is_symlink():
            shutil.rmtree(file)
print("清理完成；源码、Git、已安装的运行环境和依赖均保留。")
