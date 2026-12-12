"""Check a local static build without making network requests."""

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
        self.sample_images = []
        self.summary_count = 0
        self.excerpt_count = 0
        self.ids = set()
        self.review_ids = []
        self.review_comments = {}
        self.review_rating_ids = set()
        self.latest_review = None
        self._comment = None
        self._review_id = None

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        classes = data.get("class", "").split()
        if data.get("id"):
            self.ids.add(data["id"])
        if tag == "article" and "post-summary" in classes:
            self.summary_count += 1
        if tag == "article" and "review-item" in classes:
            self.review_ids.append(data.get("id"))
            self._review_id = data.get("id")
        if tag == "p" and "review-comment" in classes:
            self._comment = []
        if tag == "span" and "review-rating" in classes:
            self.review_rating_ids.add(self._review_id)
        if tag == "a" and "latest-review" in classes:
            self.latest_review = data.get("href")
        if tag == "p" and "post-excerpt" in classes:
            self.excerpt_count += 1
        if tag in ("img", "script", "source") and data.get("src"):
            self.urls.append(data["src"])
        if tag in ("link", "a") and data.get("href"):
            self.urls.append(data["href"])
        if tag in ("img", "source") and data.get("srcset"):
            self.urls.extend(item.strip().split()[0] for item in data["srcset"].split(",") if item.strip())
        if tag == "meta" and data.get("http-equiv", "").lower() == "refresh":
            self.urls.append(data.get("content", "").split("url=", 1)[-1])
        if tag == "img" and data.get("alt") == "同目录图片测试":
            self.sample_images.append(data.get("src", ""))

    def handle_data(self, data):
        if self._comment is not None:
            self._comment.append(data)

    def handle_endtag(self, tag):
        if tag == "p" and self._comment is not None:
            self.review_comments[self._review_id] = "".join(self._comment)
            self._comment = None
        if tag == "article":
            self._review_id = None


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
    images = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".svg", ".ico"}]
    for file in images:
        if file.stat().st_size > 3_000_000:
            raise SystemExit(f"发布图片超过 3 MB：{file.relative_to(root)} ({file.stat().st_size} 字节)")
    samples = {}
    home_parser = None
    review_parser = None
    archive_ids = set()
    archive_fragments = []
    for page in pages:
        parser = Assets()
        parser.feed(page.read_text(encoding="utf-8"))
        relative = page.relative_to(root).as_posix()
        if relative == "index.html":
            home_parser = parser
        if relative == "archives/index.html":
            archive_ids = parser.ids
        if relative == "reviews/index.html":
            review_parser = parser
        page_url = "/" + relative.removesuffix("index.html")
        samples[relative] = parser.sample_images
        for url in parser.urls:
            parts = urlsplit(url)
            if parts.netloc and parts.netloc.lower() != "seirandrich.github.io":
                continue
            if parts.scheme and parts.scheme not in {"http", "https"}:
                continue
            path = unquote(urlsplit(urljoin(page_url, url)).path).lstrip("/")
            if path.rstrip("/") in {"archives", "archives/index.html"} and parts.fragment:
                archive_fragments.append((relative, unquote(parts.fragment)))
            if not parts.path:
                continue
            candidates = {path, path.rstrip("/") + "/index.html" if path else "index.html"}
            if not candidates & files:
                raise SystemExit(f"缺失资源或大小写不匹配：{relative} -> {url}")
    for relative, fragment in archive_fragments:
        if fragment not in archive_ids:
            raise SystemExit(f"归档链接缺少目标分组：{relative} -> /archives/#{fragment}")
    if args.sample:
        home = samples.get("index.html", [])
        detail = samples.get("post/local-preview/index.html", [])
        if home or len(detail) != 1 or not detail[0].startswith("/"):
            raise SystemExit("草稿详情图片未生成，或正文图片泄漏到首页摘要。")
        if '/post/local-preview/' not in (root / 'index.html').read_text():
            raise SystemExit("预览首页未列出草稿样例。")
        math_page = (root / "post/local-preview/index.html").read_text()
        if "<math" not in math_page or "katex-display" not in math_page:
            raise SystemExit("测试样例的行内/独立公式未渲染。")
        catalog = (root / "post/bangumi-catalog-smoke/index.html").read_text()
        if 'data-bangumi-id="56706"' not in catalog or 'alt="METAL GEAR SOLID V: THE PHANTOM PAIN"' not in catalog or 'src="/_astro/' not in catalog:
            raise SystemExit("Bangumi 引用未渲染为带本地图片的作品卡片。")
        if '[[bangumi:56706]]' in catalog or '../../../data/bangumi/' in catalog:
            raise SystemExit("Bangumi 语法或源码相对路径泄漏到网页。")
        if 'data-bangumi-type="character"' not in catalog or 'alt="Arueshalae"' not in catalog or '[[bangumi:character:100656]]' in catalog:
            raise SystemExit("角色引用未渲染为带本地图片的卡片。")
        if re.search(r">[^<]*Bangumi\s+\d+[^<]*<", catalog):
            raise SystemExit("卡片仍在展示 Bangumi 编号，请检查渲染缓存是否已更新。")
        print("Bangumi 卡片、本地封面、行内引用与目录独立评语：通过")
        print("Markdown、公式、中文及空格图片路径、草稿详情图片与首页摘要：通过")
    elif "post/local-preview/index.html" in samples:
        raise SystemExit("正式构建包含了测试草稿。")
    if not args.sample and "post/bangumi-catalog-smoke/index.html" in samples:
        raise SystemExit("正式构建包含了目录测试样例。")
    if home_parser is None or home_parser.excerpt_count != int(home_parser.summary_count > 0):
        raise SystemExit("首页必须只为首篇文章显示摘要。")
    records = [json.loads(file.read_text(encoding="utf-8")) for file in Path("data/bangumi").glob("*.json") if file.stem.isdecimal()]
    entries = sorted(records,
                     key=lambda record: (record["collection"]["date"], record["subject_id"]), reverse=True)
    reviews = [record for record in entries if record["collection"]["comment"].strip()]
    if review_parser is None or review_parser.review_ids != [f"review-{record['subject_id']}" for record in entries]:
        raise SystemExit("短评页面必须包含本地全部收藏（含无短评条目），并按收藏网页日期倒序排列。")
    # HTML (and Python text reading) normalizes CRLF/CR to LF; paragraph breaks
    # and every other character must still match the source exactly.
    if review_parser.review_comments != {f"review-{record['subject_id']}": record["collection"]["comment"].replace("\r\n", "\n").replace("\r", "\n") for record in reviews}:
        raise SystemExit("短评正文与本地 JSON 不一致；空评语必须留空，不添加占位文案。")
    if review_parser.review_rating_ids != {f"review-{record['subject_id']}" for record in entries if record["collection"]["rating"] is not None}:
        raise SystemExit("收藏评分显示与本地 JSON 不一致；未评分必须留空，不补成 0 分或占位文案。")
    latest_url = f"/reviews/#review-{reviews[0]['subject_id']}" if reviews else None
    if home_parser.latest_review != latest_url:
        raise SystemExit("页眉最近短评未指向最新收藏日期对应的本地短评。")
    print(f"全部 {len(entries)} 条收藏（{len(reviews)} 条短评、{len(entries) - len(reviews)} 条无评语）、缺失评分留空、日期排序与页眉直达链接：通过")
    for stylesheet in root.rglob("*.css"):
        relative = stylesheet.relative_to(root).as_posix()
        for url in re.findall(r'url\([\'"]?([^\s\)\'\"]+)[\'"]?\)', stylesheet.read_text()):
            parts = urlsplit(url)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            asset = unquote(urlsplit(urljoin('/' + relative, url)).path).lstrip('/')
            if asset not in files:
                raise SystemExit(f"CSS 引用的字体或图片缺失：{relative} -> {url}")
    manifest = Path("data/migrations/gridea.json")
    deletion_file = Path("config/deleted-posts.json")
    deleted = json.loads(deletion_file.read_text()) if deletion_file.exists() else {}
    for slug in deleted:
        if f"post/{slug}/index.html" in files:
            raise SystemExit(f"已删除的文章仍被发布：{slug}")
    adjustments_file = Path("data/migrations/gridea-adjustments.json")
    if adjustments_file.exists():
        adjustments = json.loads(adjustments_file.read_text())
        for original, change in adjustments["assets"].items():
            if original.startswith("site/public/") and change["destination"] != original:
                if original.removeprefix("site/public/") in files:
                    raise SystemExit(f"已移除或归档的附件仍被发布：{original}")
        if "404.html" not in files or 'alt="可爱小珂"' not in (root / "404.html").read_text():
            raise SystemExit("缺少小珂 404 页面。")
    if manifest.exists():
        articles = [article for article in json.loads(manifest.read_text())["articles"] if article["slug"] not in deleted]
        for article in articles:
            if f"post/{article['slug']}/index.html" not in files:
                raise SystemExit(f"旧文章网址未保留：{article['slug']}")
        home = (root / "index.html").read_text()
        archive = (root / "archives/index.html").read_text()
        for article in articles:
            # Hidden posts may still be linked explicitly inside Old World Blues.
            if article["unlisted"] and f'data-slug="{article["slug"]}"' in home:
                raise SystemExit(f"隐藏文章出现在首页列表：{article['slug']}")
            if article["unlisted"] and f'href="/post/{article["slug"]}/"' in archive:
                raise SystemExit(f"隐藏文章出现在归档列表：{article['slug']}")
        print(f"旧文章的 {len(articles)} 个保留网址、{len(deleted)} 个删除记录与列表可见性：通过")
    largest = max((p.stat().st_size for p in images), default=0)
    print(f"静态构建检查通过：{len(pages)} 个 HTML 页面，资源均存在；{len(images)} 张图片，最大 {largest / 1_000_000:.2f} MB。")


if __name__ == "__main__":
    main()
