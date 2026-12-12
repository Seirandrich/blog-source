"""Fetch public Bangumi logs into a disposable, resumable import workspace.

No API token or cookies. Article bodies and raw HTML stay in .work, never in
the collection database. The Node importer creates the editable Markdown.
"""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urljoin, urlsplit

import bangumi
from bangumi_sync import Document, Node, Fetcher, now, write_json


ROOT = Path(__file__).resolve().parent.parent
BEIJING = timezone(timedelta(hours=8))


def require(value, message):
    if not value:
        raise ValueError(message)


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def date_from_text(value):
    match = re.search(r"\b(\d{4}-\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2})\b", value)
    require(match, "日志缺少明确的原始发布日期")
    return datetime.strptime(match[1], "%Y-%m-%d %H:%M").replace(tzinfo=BEIJING).isoformat()


def parse_list(text, username, page_number):
    tree = Document(text).root
    header = tree.find(lambda n: n.attrs.get("id") == "headerProfile")
    require(header and header.find(lambda n: n.tag == "a" and urlsplit(n.attrs.get("href", "")).path == f"/user/{username}"), "日志列表账号不符或页面不可读")
    container = tree.find(lambda n: n.attrs.get("id") == "entry_list")
    require(container is not None, "未找到日志列表，不能把错误页面当作空日志")
    rows = []
    for heading in container.nodes():
        if heading.tag != "h2" or not heading.has_class("title"):
            continue
        link = heading.find(lambda n: n.tag == "a")
        match = re.fullmatch(r"/blog/([1-9]\d*)", urlsplit(link.attrs.get("href", "")).path) if link else None
        require(match and link.text().strip(), "日志列表缺少标题或 ID")
        rows.append({"id": int(match[1]), "title": link.text().strip()})
    require(len({row["id"] for row in rows}) == len(rows), "日志分页内有重复 ID")
    pages = {page_number}
    for link in tree.nodes():
        parts = urlsplit(link.attrs.get("href", ""))
        if link.tag == "a" and parts.path == f"/user/{username}/blog":
            value = parse_qs(parts.query).get("page", [""])[0]
            if value.isdigit():
                pages.add(int(value))
    require(max(pages) <= 1000, "日志分页超出合理范围")
    require(rows or page_number == max(pages) == 1, "日志列表分页为空")
    return {"rows": rows, "last_page": max(pages)}


def serialize(node):
    # Reconstruct just the article DOM, not scripts, comments or page controls.
    import html
    from bangumi_sync import VOID_TAGS
    if isinstance(node, str):
        return html.escape(node, quote=False)
    if node.tag in {"script", "style"}:
        return ""
    attrs = "".join(f' {key}="{html.escape(value or "", quote=True)}"' for key, value in node.attrs.items())
    opening = f"<{node.tag}{attrs}>" if node.tag else ""
    return opening + "".join(serialize(child) for child in node.children) + (f"</{node.tag}>" if node.tag and node.tag not in VOID_TAGS else "")


def parse_blog(text, key, username):
    tree = Document(text).root
    entry = tree.find(lambda n: n.attrs.get("id") == "viewEntry")
    require(entry is not None, f"日志 {key} 未找到正文容器；页面可能不可读")
    author = entry.find(lambda n: n.has_class("author"))
    require(author and author.find(lambda n: n.tag == "a" and urlsplit(n.attrs.get("href", "")).path == f"/user/{username}"), f"日志 {key} 作者不是 {username}")
    header = entry.find(lambda n: n.has_class("header"))
    require(header is not None, f"日志 {key} 缺少标题区")
    title = header.find(lambda n: n.tag == "h1")
    time = header.find(lambda n: n.has_class("time"))
    body = entry.find(lambda n: n.attrs.get("id") == "entry_content")
    require(title and title.text().strip() and time and body is not None, f"日志 {key} 缺少标题、日期或正文")
    tags_node = header.find(lambda n: n.has_class("tags"))
    tags = [n.text().strip() for n in tags_node.nodes() if n.tag == "a"] if tags_node else []
    related = tree.find(lambda n: n.has_class("entry-related-subjects"))
    subjects = {}
    if related:
        for n in related.nodes():
            match = re.fullmatch(r"/subject/([1-9]\d*)", urlsplit(n.attrs.get("href", "")).path)
            if n.tag == "a" and match and n.text().strip():
                subjects[int(match[1])] = n.text().strip()
    url = f"https://bangumi.tv/blog/{key}"
    images = []
    for n in body.nodes():
        if n.tag != "img":
            continue
        source = n.attrs.get("src", "")
        require(source, f"日志 {key} 有缺少地址的图片")
        absolute = urljoin(url, source)
        require(urlsplit(absolute).scheme in {"https", "http"}, f"日志 {key} 图片地址不受支持")
        if absolute not in images:
            images.append(absolute)
    return {"id": key, "username": username, "url": url,
            "title": title.text().strip(), "date": date_from_text(time.text()),
            "tags": list(dict.fromkeys(tags)),
            "subjects": [{"id": k, "name": v} for k, v in subjects.items()],
            "body_html": "".join(serialize(child) for child in body.children), "images": images}


def save_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def image_suffix(content):
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content[:6] in {b"GIF87a", b"GIF89a"}:
        return ".gif"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return ".webp"
    raise ValueError("图片响应不是 JPEG／PNG／GIF／WebP，未将错误页当作图片")


def fetch_blogs(root, username="seiran", keys=(), *, resume=False, fetcher=None):
    fetcher = fetcher or Fetcher()
    work = root / ".work/bangumi-blogs"
    work.mkdir(parents=True, exist_ok=True)
    rules_file = root / "config/bangumi-blog-migration.json"
    rules = bangumi.read_json(rules_file).get("placeholder_images", []) if rules_file.is_file() else []
    rows, pages = [], []
    if not keys:
        page, last_page = 1, 1
        while page <= last_page:
            url = f"https://bangumi.tv/user/{username}/blog" + (f"?page={page}" if page > 1 else "")
            raw = fetcher.get(url, 10_000_000)
            parsed = parse_list(raw.decode("utf-8"), username, page)
            rows.extend(parsed["rows"])
            last_page = max(last_page, parsed["last_page"])
            save_bytes(work / f"list-{page}.html", raw)
            pages.append({"url": url, "count": len(parsed["rows"])})
            print(f"日志列表第 {page} 页：{len(parsed['rows'])} 篇", flush=True)
            page += 1
        require(len({r["id"] for r in rows}) == len(rows), "翻页时日志重复，可能发生新增或删除，请重试")
        latest = parse_list(fetcher.get(pages[0]["url"], 10_000_000).decode("utf-8"), username, 1)
        first = parse_list((work / "list-1.html").read_text(encoding="utf-8"), username, 1)
        require(latest == first, "采集期间日志列表改变，请重新运行")
    else:
        rows = [{"id": key} for key in dict.fromkeys(keys)]
    report = {"schema_version": 1, "username": username, "fetched_at": now(), "scope": "all" if not keys else "selected",
              "pages": pages, "discovered_ids": [r["id"] for r in rows], "articles": [], "failures": [], "complete": False}
    write_json(work / "manifest.json", report)
    for index, row in enumerate(rows, 1):
        key = row["id"]
        directory = work / str(key)
        directory.mkdir(parents=True, exist_ok=True)
        try:
            cache = directory / "page.html"
            raw = cache.read_bytes() if resume and cache.is_file() else fetcher.get(f"https://bangumi.tv/blog/{key}", 10_000_000)
            article = parse_blog(raw.decode("utf-8"), key, username)
            require(not row.get("title") or row["title"] == article["title"], f"日志 {key} 标题在列表与正文不一致，请重试")
            save_bytes(cache, raw)
            article["assets"] = []
            for source in article["images"]:
                replacement = next((r for r in rules if r["blog_id"] == key and r["host"] == urlsplit(source).hostname), None)
                stem = sha256(source.encode())
                existing = sorted((work / "images").glob(stem + ".*"))
                existing = [p for p in existing if p.suffix in {".jpg", ".png", ".webp", ".gif"}]
                if replacement:
                    local = (root / replacement["file"]).resolve()
                    require(local.is_relative_to(root.resolve()), "占位图必须保存在源码仓库内")
                    content = local.read_bytes()
                    require(len(content) <= 3_000_000, "占位图超过 3 MB")
                    stem = "placeholder-" + sha256(content)
                else:
                    content = existing[0].read_bytes() if existing else fetcher.get(source, 50_000_000)
                suffix = image_suffix(content)
                destination = work / "images" / (stem + suffix)
                if not destination.exists():
                    save_bytes(destination, content)
                asset = {"url": source, "file": destination.relative_to(work).as_posix(),
                         "sha256": sha256(content), "bytes": len(content)}
                if replacement:
                    asset["replacement"] = {field: replacement[field] for field in ["file", "alt", "reason"]}
                article["assets"].append(asset)
            write_json(directory / "article.json", article)
            report["articles"].append({"id": key, "title": article["title"], "images": len(article["images"]),
                                       "file": f"{key}/article.json", "sha256": sha256((directory / "article.json").read_bytes())})
            print(f"日志 {index}/{len(rows)}：{key}，{len(article['images'])} 张配图", flush=True)
        except (ValueError, RuntimeError, OSError, UnicodeError) as error:
            report["failures"].append({"id": key, "reason": str(error)})
            print(f"日志 {key} 暂未完成：{error}", flush=True)
        write_json(work / "manifest.json", report)
    report["complete"] = not report["failures"]
    write_json(work / "manifest.json", report)
    print(f"已取得 {len(report['articles'])}/{len(rows)} 篇日志；下载结果：{work / 'manifest.json'}", flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description="读取公开日志与图片到 .work；无需 Token 或 Cookie，不修改已有文章")
    parser.add_argument("ids", nargs="*", type=int, help="可选日志 ID；不填则扫描全部公开日志")
    parser.add_argument("--username", default="seiran")
    parser.add_argument("--resume", action="store_true", help="复用已取得的正文与图片，重新核对日志列表并重试失败项")
    args = parser.parse_args()
    require(re.fullmatch(r"[A-Za-z0-9_-]+", args.username), "用户名格式无效")
    require(all(key > 0 for key in args.ids), "日志 ID 必须是正整数")
    try:
        report = fetch_blogs(ROOT, args.username, args.ids, resume=args.resume)
    except (ValueError, RuntimeError, OSError) as error:
        print(f"日志下载未完成：{error}\n已保存的断点可用 --resume 继续；无需发送任何凭证。")
        return 1
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
