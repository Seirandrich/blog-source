"""Fetch only the legacy assets listed in config/gridea-assets.json."""

import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

root = Path(__file__).resolve().parents[1]
destination = root / ".work/gridea-downloads"
destination.mkdir(parents=True, exist_ok=True)
for item in json.loads((root / "config/gridea-assets.json").read_text()):
    target = destination / item["filename"]
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == item["sha256"]:
        print(f"已校验：{target.name}")
        continue
    request = Request(item["url"], headers={"User-Agent": "Seiran-blog-migration/1"})
    with urlopen(request, timeout=30) as response:
        data = response.read(30_000_001)
    if len(data) > 30_000_000 or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise SystemExit(f"下载内容与迁移记录不一致：{item['filename']}")
    temporary = target.with_suffix(target.suffix + ".part")
    temporary.write_bytes(data)
    temporary.replace(target)
    print(f"已下载并校验：{target.name}")
