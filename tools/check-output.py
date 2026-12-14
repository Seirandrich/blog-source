"""Check a local static build without making network requests."""

import argparse
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
        self.rss_discovery = []
        self.rss_footer = []
        self._footer = False
        self.sample_images = []
        self.image_attributes = []
        self.summary_count = 0
        self.summary_slugs = []
        self.excerpt_count = 0
        self.pagination_count = 0
        self.pagination_links = []
        self.pagination_current = []
        self._pagination = False
        self.ids = set()
        self.review_ids = []
        self.review_comments = {}
        self.review_rating_ids = set()
        self.review_item_tags = {}
        self.review_tag_counts = {}
        self._filter_tag = None
        self._tag_count = None
        self.latest_review = None
        self._comment = None
        self._review_id = None

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        classes = data.get("class", "").split()
        if tag == "footer":
            self._footer = True
        if tag == "link" and "alternate" in data.get("rel", "").split() and data.get("type") == "application/rss+xml":
            self.rss_discovery.append(data.get("href"))
        if tag == "a" and self._footer and data.get("type") == "application/rss+xml":
            self.rss_footer.append(data.get("href"))
        if data.get("id"):
            self.ids.add(data["id"])
        if tag == "article" and "post-summary" in classes:
            self.summary_count += 1
            self.summary_slugs.append(data.get("data-slug"))
        if tag == "article" and "review-item" in classes:
            self.review_ids.append(data.get("id"))
            self._review_id = data.get("id")
            self.review_item_tags[self._review_id] = json.loads(data["data-review-tags"])
        if tag in ("button", "label") and "data-review-tag" in data:
            self._filter_tag = data["data-review-tag"]
        if tag == "span" and "review-tag-count" in classes and self._filter_tag is not None:
            self._tag_count = []
        if tag == "p" and "review-comment" in classes:
            self._comment = []
        if tag == "span" and "review-rating" in classes:
            self.review_rating_ids.add(self._review_id)
        if tag == "a" and "latest-review" in classes:
            self.latest_review = data.get("href")
        if tag == "p" and "post-excerpt" in classes:
            self.excerpt_count += 1
        if tag == "nav" and "post-pagination" in classes:
            self.pagination_count += 1
            self._pagination = True
        if self._pagination:
            if tag == "a":
                self.pagination_links.append(data)
            if data.get("aria-current") == "page":
                self.pagination_current.append(data.get("aria-label"))
        if tag in ("img", "script", "source", "audio") and data.get("src"):
            self.urls.append(data["src"])
        if tag == "img":
            self.image_attributes.append(data)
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
        if self._tag_count is not None:
            self._tag_count.append(data)

    def handle_endtag(self, tag):
        if tag == "footer":
            self._footer = False
        if tag == "span" and self._tag_count is not None:
            self.review_tag_counts[self._filter_tag] = int("".join(self._tag_count))
            self._tag_count = None
        if tag in ("button", "label"):
            self._filter_tag = None
        if tag == "p" and self._comment is not None:
            self.review_comments[self._review_id] = "".join(self._comment)
            self._comment = None
        if tag == "article":
            self._review_id = None
        if tag == "nav":
            self._pagination = False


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
    listing_pages = {}
    review_parser = None
    archive_parser = None
    archive_ids = set()
    archive_fragments = []
    for page in pages:
        parser = Assets()
        parser.feed(page.read_text(encoding="utf-8"))
        relative = page.relative_to(root).as_posix()
        if parser.rss_discovery != ["https://seirandrich.github.io/rss.xml"] or parser.rss_footer != ["/rss.xml"]:
            raise SystemExit(f"{relative}：RSS 自动发现链接或页脚订阅入口缺失。")
        if relative == "index.html":
            home_parser = parser
        if relative == "index.html" or re.fullmatch(r"page/[^/]+/index.html", relative):
            listing_pages[relative] = parser
        if relative == "archives/index.html":
            archive_ids = parser.ids
            archive_parser = parser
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
        fallback_page = (root / "post/image-fallback-smoke/index.html").read_text()
        if any(name in fallback_page for name in ["missing-cover.jpg", "missing-body.png", "missing-public-image.png", "missing-html.jpg", "missing-1.webp", "missing-2.webp"]):
            raise SystemExit("缺失图片未全部替换成 cutecarlotta。")
        fallback_parser = Assets()
        fallback_parser.feed(fallback_page)
        replaced = [image for image in fallback_parser.image_attributes
                    if image.get("alt") in {"缺失正文图", "缺失引用图"} or image.get("class") == "cover"]
        if len(replaced) != 3 or any(image.get("width") != "478" or image.get("height") != "474" for image in replaced) or "/_images/cutecarlotta.jpg" not in fallback_page:
            raise SystemExit("缺图样例未生成封面／正文及 HTML 占位图。")
        detail = samples.get("post/local-preview/index.html", [])
        if any(parser.sample_images for parser in listing_pages.values()) or len(detail) != 1 or not detail[0].startswith("/"):
            raise SystemExit("草稿详情图片未生成，或正文图片泄漏到首页摘要。")
        if not any('/post/local-preview/' in parser.urls for parser in listing_pages.values()):
            raise SystemExit("预览文章列表未列出草稿样例。")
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
    if home_parser is None:
        raise SystemExit("缺少首页。")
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
    if review_parser.review_item_tags != {f"review-{record['subject_id']}": record["collection"]["tags"] for record in entries}:
        raise SystemExit("短评筛选所用标签必须与本地收藏 JSON 一致。")
    tag_counts = Counter(tag for record in entries for tag in set(record["collection"]["tags"]) if tag.strip())
    tag_counts[""] = len(entries)
    if review_parser.review_tag_counts != dict(tag_counts):
        raise SystemExit("右侧标签必须覆盖本地全部收藏标签，并按收藏条目去重计数。")
    print(f"短评标签筛选：{len(tag_counts) - 1} 个标签及逐项数量与本地 JSON 一致。")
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
    if "404.html" not in files or 'alt="可爱小珂"' not in (root / "404.html").read_text():
        raise SystemExit("缺少小珂 404 页面。")
    source = subprocess.run(["node", str(Path(__file__).with_name("check-content.mjs")), "--post-manifest"],
                            capture_output=True, text=True)
    if source.returncode:
        raise SystemExit(source.stderr or "无法读取 Markdown 文章清单。")
    posts = [post for post in json.loads(source.stdout)
             if args.sample or not (post["fixture"] or post["draft"])]
    expected_pages = {f"post/{post['slug']}/index.html" for post in posts}
    actual_pages = {file for file in files if file.startswith("post/") and file.endswith("/index.html")}
    if actual_pages != expected_pages:
        raise SystemExit(f"文章页面与 Markdown 不一致：缺失 {sorted(expected_pages - actual_pages)}；多余 {sorted(actual_pages - expected_pages)}")
    try:
        rss = ET.parse(root / "rss.xml").getroot()
    except (OSError, ET.ParseError) as error:
        raise SystemExit(f"RSS 文件缺失或 XML 无效：{error}") from error
    if rss.tag != "rss" or rss.get("version") != "2.0" or any(not rss.findtext(f"channel/{field}") for field in ("title", "link", "description")):
        raise SystemExit("RSS 频道信息不完整。")
    rss_items = rss.findall("channel/item")
    rss_dates = {f"https://seirandrich.github.io/post/{post['slug']}/": post["timestamp"]
                 for post in posts if not (post["fixture"] or post["draft"] or post["unlisted"])}
    if Counter(item.findtext("link") for item in rss_items) != Counter(rss_dates.keys()):
        raise SystemExit("RSS 收录范围与 Markdown 不一致，必须排除草稿、隐藏文章及测试样例。")
    published = []
    for item in rss_items:
        url = item.findtext("link")
        guid = item.find("guid")
        if guid is None or guid.text != url or guid.get("isPermaLink") != "true" or not item.findtext("title") or not item.findtext("description"):
            raise SystemExit(f"RSS 标题、摘要或稳定标识不完整：{url}")
        try:
            date = parsedate_to_datetime(item.findtext("pubDate", ""))
        except (ValueError, TypeError) as error:
            raise SystemExit(f"RSS 发布日期无效：{url}") from error
        if date.tzinfo is None or date.timestamp() * 1000 != rss_dates[url]:
            raise SystemExit(f"RSS 日期未保留 Markdown 中的原始发布时间：{url}")
        published.append(date)
    if published != sorted(published, reverse=True):
        raise SystemExit("RSS 必须按文章发布日期倒序排列，不受置顶影响。")
    print(f"RSS：{len(rss_items)} 篇正式文章，XML、收录范围、日期、链接及订阅入口检查通过。")
    listed_posts = sorted((post for post in posts if not post["unlisted"]),
                          key=lambda post: (not post["pinned"], -post["timestamp"], post["slug"]))
    listed_slugs = [post["slug"] for post in listed_posts]
    page_count = max(1, (len(listed_slugs) + 19) // 20)
    page_urls = ["/" if number == 1 else f"/page/{number}/" for number in range(1, page_count + 1)]
    listing_files = [url.lstrip("/") + "index.html" for url in page_urls]
    if set(listing_pages) != set(listing_files):
        raise SystemExit("首页分页数量或网址不正确，存在缺页或多余页面。")
    for index, file in enumerate(listing_files):
        parser = listing_pages[file]
        expected_slugs = listed_slugs[index * 20:(index + 1) * 20]
        if parser.summary_slugs != expected_slugs:
            raise SystemExit(f"{file}：文章分页、置顶／日期排序或 draft／unlisted 过滤与 Markdown 不一致。")
        if parser.excerpt_count != int(bool(expected_slugs)):
            raise SystemExit(f"{file}：每页必须只为首篇文章显示摘要。")
        if parser.pagination_count != int(page_count > 1):
            raise SystemExit(f"{file}：多页时应显示分页导航，单页时应隐藏。")
        if page_count > 1:
            if parser.pagination_current != [f"第 {index + 1} 页"]:
                raise SystemExit(f"{file}：当前页码标记不正确。")
            if {link.get("href") for link in parser.pagination_links} != set(page_urls) - {page_urls[index]}:
                raise SystemExit(f"{file}：分页链接缺失或包含无效页码。")
            previous = [link.get("href") for link in parser.pagination_links if link.get("rel") == "prev"]
            following = [link.get("href") for link in parser.pagination_links if link.get("rel") == "next"]
            if previous != ([page_urls[index - 1]] if index > 0 else []) or following != ([page_urls[index + 1]] if index + 1 < page_count else []):
                raise SystemExit(f"{file}：上一页／下一页指向不正确。")
    listed = set(listed_slugs)
    archived = {match[1] for url in archive_parser.urls
                if (match := re.fullmatch(r"/post/([^/]+)/", url))} if archive_parser else set()
    if archive_parser is None or archived != listed:
        raise SystemExit("归档列表与 Markdown 的 draft／unlisted 设置不一致。")
    print(f"Markdown 的 {len(posts)} 个文章网址、{len(listed)} 篇列表文章、首页 {page_count} 页（每页最多 20 篇）、排序与草稿／隐藏规则：通过")
    largest = max((p.stat().st_size for p in images), default=0)
    print(f"静态构建检查通过：{len(pages)} 个 HTML 页面，资源均存在；{len(images)} 张图片，最大 {largest / 1_000_000:.2f} MB。")


if __name__ == "__main__":
    main()
