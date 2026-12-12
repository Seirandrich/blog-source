"""Check a local static build without making network requests."""

import argparse
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
        self.sample_images = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag in ("img", "script", "source") and data.get("src"):
            self.urls.append(data["src"])
        if tag in ("link", "a") and data.get("href"):
            self.urls.append(data["href"])
        if tag == "img" and data.get("alt") == "同目录图片测试":
            self.sample_images.append(data.get("src", ""))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("directory", type=Path)
    cli.add_argument("--sample", action="store_true")
    args = cli.parse_args()
    root = args.directory.resolve()
    pages = sorted(root.rglob("*.html"))
    if not pages:
        raise SystemExit(f"没有找到构建页面：{root}")
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    samples = {}
    for page in pages:
        parser = Assets()
        parser.feed(page.read_text(encoding="utf-8"))
        relative = page.relative_to(root).as_posix()
        page_url = "/" + relative.removesuffix("index.html")
        samples[relative] = parser.sample_images
        for url in parser.urls:
            parts = urlsplit(url)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            path = unquote(urlsplit(urljoin(page_url, url)).path).lstrip("/")
            candidates = {path, path.rstrip("/") + "/index.html" if path else "index.html"}
            if not candidates & files:
                raise SystemExit(f"缺失资源或大小写不匹配：{relative} -> {url}")
    if args.sample:
        home = samples.get("index.html", [])
        detail = samples.get("post/local-preview/index.html", [])
        if len(home) != 1 or home != detail or not home[0].startswith("/"):
            raise SystemExit("草稿样例未生成，或首页和详情页的同目录图片地址不一致。")
        print("Markdown、中文及空格图片路径、首页与详情页资源一致性：通过")
    elif "post/local-preview/index.html" in samples:
        raise SystemExit("正式构建包含了测试草稿。")
    print(f"静态构建检查通过：{len(pages)} 个 HTML 页面，资源均存在。")


if __name__ == "__main__":
    main()
