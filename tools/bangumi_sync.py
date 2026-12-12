"""Read current public completed collections and local thumbnails; no login required.

Run explicitly; ordinary site builds never call this module. Collection dates,
ratings, tags and comments all come from the same public collection rows.
"""

import argparse
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import Request, urlopen

import bangumi


TYPES = ("book", "anime", "music", "game", "real")
USER_AGENT = "Seirandrich/blog-source/1.0 (https://github.com/Seirandrich/blog-source)"
MAX_IMAGE_BYTES = 3_000_000
REQUEST_ATTEMPTS = 5
RETRYABLE_HTTP = {429, 500, 502, 503, 504}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def wait_before_retry(attempt, label, retry_after=""):
    seconds = min(5 * 2 ** attempt, 30)
    if retry_after.isdigit():
        seconds = max(seconds, int(retry_after))
    elif retry_after:
        try:
            requested = parsedate_to_datetime(retry_after)
            if requested.tzinfo is None:
                requested = requested.replace(tzinfo=timezone.utc)
            seconds = max(seconds, math.ceil((requested - datetime.now(timezone.utc)).total_seconds()))
        except (TypeError, ValueError, OverflowError):
            pass
    if seconds > 60:
        raise RuntimeError(f"{label}；服务器要求等待 {seconds} 秒，已停止本次请求，请稍后从断点重跑")
    print(f"{label}；等待 {seconds} 秒后重试（第 {attempt + 2}/{REQUEST_ATTEMPTS} 次请求）", flush=True)
    time.sleep(seconds)


def write_json(path, value):
    content = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    try:
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return True


class Node:
    def __init__(self, tag="", attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def has_class(self, name):
        return name in self.attrs.get("class", "").split()

    def nodes(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.nodes()

    def find(self, predicate):
        return next((node for node in self.nodes() if predicate(node)), None)

    def text(self):
        if self.tag in {"script", "style"}:
            return ""
        if self.tag == "br":
            return "\n"
        if self.tag == "img":
            return self.attrs.get("alt", "")
        return "".join(child.text() if isinstance(child, Node) else child for child in self.children)


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.stack = [self.root]
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def mandatory(node, predicate, description):
    found = node.find(predicate)
    bangumi.require(found is not None, "收藏网页", f"缺少 {description}；可能是登录、限流或页面结构变化")
    return found


def parse_page(html, url, username, subject_type):
    tree = Document(html).root
    expected_path = f"/{subject_type}/list/{username}/collect"
    bangumi.require(urlsplit(url).path == expected_path, url, "不是已完成收藏页")
    header = mandatory(tree, lambda n: n.attrs.get("id") == "headerProfile", "用户资料区")
    mandatory(header, lambda n: n.tag == "a" and n.attrs.get("href") == f"/user/{username}", "目标用户")
    tab = mandatory(header, lambda n: n.tag == "a" and n.has_class("focus") and urlsplit(n.attrs.get("href", "")).path == expected_path, "已完成收藏标签")
    count_match = re.search(r"[（(]\s*(\d+)\s*[)）]", tab.text())
    bangumi.require(count_match is not None, url, "无法读取收藏总数")
    total = int(count_match[1])
    container = tree.find(lambda n: n.attrs.get("id") == "browserItemList")
    bangumi.require(container is not None or total == 0, url, "缺少收藏列表")
    items = [] if container is None else [n for n in container.children if isinstance(n, Node) and n.tag == "li" and n.attrs.get("id", "").startswith("item_")]
    records, unavailable = [], {}
    for item in items:
        match = re.fullmatch(r"item_([1-9]\d*)", item.attrs["id"])
        bangumi.require(match is not None, url, "作品 ID 格式错误")
        key = int(match[1])
        heading = mandatory(item, lambda n: n.tag == "h3", "作品标题")
        link = mandatory(heading, lambda n: n.tag == "a" and n.attrs.get("href") == f"/subject/{key}", "作品链接")
        original = heading.find(lambda n: n.tag == "small")
        title = link.text().strip()
        information = mandatory(item, lambda n: n.tag == "p" and n.has_class("info"), "作品信息")
        collection = mandatory(item, lambda n: n.has_class("collectInfo"), "收藏字段")
        date_node = mandatory(collection, lambda n: n.has_class("tip_j"), "收藏日期")
        date_raw = date_node.text().strip()
        bangumi.require(re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", date_raw) is not None, url, f"{key} 的日期不是明确日期：{date_raw!r}")
        normalized_date = date(*map(int, date_raw.split("-"))).isoformat()
        star = collection.find(lambda n: n.has_class("starlight"))
        rating = None
        if star is not None:
            score = re.search(r"\bstars(10|[1-9])\b", star.attrs.get("class", ""))
            bangumi.require(score is not None, url, f"{key} 的星级无法读取")
            rating = int(score[1])
        tag_node = collection.find(lambda n: n.has_class("tip") and re.match(r"\s*标签\s*[:：]", n.text()))
        tags = re.sub(r"^\s*标签\s*[:：]\s*", "", tag_node.text()).split() if tag_node else []
        box = item.find(lambda n: n.has_class("comment-box"))
        comment_node = box.find(lambda n: n.has_class("text")) if box else None
        bangumi.require(box is None or comment_node is not None, url, f"{key} 的短评容器无法解析")
        image = item.find(lambda n: n.tag == "img" and n.has_class("cover"))
        observed_image = urljoin(url, image.attrs.get("src", "")) if image and image.attrs.get("src") else None
        source_image = observed_image
        if not observed_image or "no_icon_subject" in observed_image or "/pic/cover/" not in observed_image:
            source_image = None
            unavailable[str(key)] = {"reason": "website_placeholder" if observed_image else "missing_source_url", "observed_url": observed_image}
        records.append({
            "schema_version": 1,
            "subject_id": key,
            "subject": {"name": original.text().strip() if original else title, "name_cn": title if original else "", "type": subject_type,
                        "info": information.text().strip(), "url": f"https://bangumi.tv/subject/{key}",
                        "cover": {"source_url": source_image, "local_path": None}},
            "collection": {"username": username, "status": "done", "rating": rating, "tags": tags,
                           "comment": comment_node.text().strip() if comment_node else "", "date": normalized_date,
                           "date_raw": date_raw, "date_precision": "day", "private": False},
            "source": {"method": "public_collection_html", "url": url.split("#")[0] + f"#item_{key}"},
        })
    current_page = int(parse_qs(urlsplit(url).query).get("page", ["1"])[0])
    next_url = None
    for node in tree.nodes():
        if node.tag != "a" or not node.has_class("p"):
            continue
        candidate = urljoin(url, node.attrs.get("href", ""))
        parts = urlsplit(candidate)
        if parts.hostname not in bangumi.BANGUMI_HOSTS or parts.path != expected_path:
            continue
        page = parse_qs(parts.query).get("page", [""])[0]
        if page.isdigit() and int(page) == current_page + 1:
            next_url = candidate
            break
    bangumi.require(total == 0 or bool(records), url, "非空收藏总数却没有条目")
    return {"url": url, "total": total, "records": records, "unavailable_images": unavailable, "next_url": next_url}


class Fetcher:
    def __init__(self, delay=0.7):
        self.delay, self.last_request = delay, 0.0

    def get(self, url, limit):
        parts = bangumi.web_url(url, "下载地址")
        bangumi.require(parts.hostname in bangumi.BANGUMI_HOSTS | {"lain.bgm.tv"}, url, "不支持的下载域名")
        for attempt in range(REQUEST_ATTEMPTS):
            time.sleep(max(0, self.delay - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            try:
                request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
                with urlopen(request, timeout=25) as response:
                    bangumi.require(urlsplit(response.url).hostname in bangumi.BANGUMI_HOSTS | {"lain.bgm.tv"}, url, "下载跳转至非预期域名")
                    content = response.read(limit + 1)
                    bangumi.require(len(content) <= limit, url, f"下载超过 {limit} 字节上限")
                    return content
            except HTTPError as error:
                code, retry = error.code, error.headers.get("Retry-After", "")
                error.close()
                if code in RETRYABLE_HTTP and attempt < REQUEST_ATTEMPTS - 1:
                    wait_before_retry(attempt, f"{parts.hostname}{parts.path} 返回 HTTP {code}", retry)
                    continue
                raise RuntimeError(f"HTTP {code}（已尝试 {attempt + 1} 次）") from None
            except (URLError, TimeoutError, OSError):
                if attempt == REQUEST_ATTEMPTS - 1:
                    raise RuntimeError(f"网络读取失败（已尝试 {REQUEST_ATTEMPTS} 次）") from None
                wait_before_retry(attempt, f"{parts.hostname}{parts.path} 网络读取失败")


def image_extension(content):
    bangumi.require(0 < len(content) <= MAX_IMAGE_BYTES, "缩略图", "图片为空或超过 3 MB")
    if content.startswith(b"\xff\xd8\xff") and content.rstrip().endswith(b"\xff\xd9"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n") and b"IEND" in content[-16:]:
        return ".png"
    if content[:6] in {b"GIF87a", b"GIF89a"} and content.rstrip().endswith(b";"):
        return ".gif"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP" and len(content) >= 20:
        return ".webp"
    raise ValueError("响应不是支持的完整图片（可能是登录页或错误页）")


def read_collection_pages(username, types, work, fetcher, fresh=False):
    all_records, missing, counts, pages = {}, {}, {}, []
    for subject_type in types:
        url = f"https://bangumi.tv/{subject_type}/list/{username}/collect"
        first, ids, page_number, expected = None, set(), 1, None
        while url:
            cache = work / "pages" / f"{subject_type}-{page_number}.json"
            cached = cache.is_file() and not fresh
            if cached:
                page = bangumi.read_json(cache)
                bangumi.require(page["url"] == url, cache, "缓存地址不符，请使用 --fresh")
            else:
                print(f"正在读取 {subject_type} 第 {page_number} 页…", flush=True)
                try:
                    content = fetcher.get(url, 5_000_000).decode("utf-8")
                except RuntimeError as error:
                    raise RuntimeError(f"{subject_type} 第 {page_number} 页（{url}）：{error}") from None
                page = parse_page(content, url, username, subject_type)
                page["captured_at"] = now()
                write_json(cache, page)
            if first is None:
                first, expected = page, page["total"]
            bangumi.require(page["total"] == expected, url, "翻页期间收藏总数变化，请使用 --fresh 重扫")
            for record in page["records"]:
                key = record["subject_id"]
                bangumi.require(key not in all_records, url, f"重复作品 {key}，不能声明抓取完整")
                all_records[key] = record
                ids.add(key)
            missing.update(page["unavailable_images"])
            pages.append({"url": url, "captured_at": page["captured_at"], "count": len(page["records"])})
            print(f"{subject_type} 第 {page_number} 页：{len(ids)}/{expected}" + ("（读取缓存）" if cached else ""), flush=True)
            url = page["next_url"]
            page_number += 1
            bangumi.require(page_number <= 1000, subject_type, "分页异常")
        bangumi.require(len(ids) == expected, subject_type, f"条目数量不完整：{len(ids)}/{expected}")
        # Re-read the leading page after pagination, including after a resumed run.
        print(f"正在复核 {subject_type} 首页…", flush=True)
        try:
            latest = parse_page(fetcher.get(first["url"], 5_000_000).decode("utf-8"), first["url"], username, subject_type)
        except RuntimeError as error:
            raise RuntimeError(f"{subject_type} 首页复核（{first['url']}）：{error}") from None
        bangumi.require(latest["total"] == expected and latest["records"] == first["records"], subject_type, "采集期间首页记录变化，请使用 --fresh 重扫")
        counts[subject_type] = {"expected": expected, "collected": len(ids)}
    return all_records, missing, counts, pages


def pending_entry(record, details):
    return {"subject_id": record["subject_id"], "name": record["subject"]["name_cn"] or record["subject"]["name"],
            "subject_url": record["subject"]["url"], "collection_url": record["source"]["url"],
            "source_url": record["subject"]["cover"]["source_url"],
            "r18_tag_hint": any(tag.lower() in {"nsfw", "r18", "r-18", "18禁"} for tag in record["collection"]["tags"]),
            **details}


def field_changes(before, after, prefix=""):
    changes = {}
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(before.keys() | after.keys()):
            changes.update(field_changes(before.get(key), after.get(key), f"{prefix}.{key}" if prefix else key))
    elif before != after:
        changes[prefix] = {"before": before, "after": after}
    return changes


def summarize_changes(before, records):
    changes = []
    for key, record in sorted(records.items()):
        if before[key] is None:
            changes.append({"subject_id": key, "kind": "added"})
        else:
            fields = field_changes(before[key], record)
            if fields:
                changes.append({"subject_id": key, "kind": "updated", "fields": fields})
    added = sum(item["kind"] == "added" for item in changes)
    return {"added_records": added, "changed_records": len(changes) - added,
            "unchanged_records": len(records) - len(changes), "updated_records": len(changes), "changes": changes}


def synchronize(username, types, work, data, reports, fetcher, fresh=False, *, snapshot_loader=None, method="public_collection_html", mode="update"):
    work.mkdir(parents=True, exist_ok=True)
    options = {"username": username, "types": list(types), "method": method, "mode": mode}
    options_path = work / "options.json"
    if options_path.exists() and not fresh:
        bangumi.require(bangumi.read_json(options_path) == options, work, "断点参数不同，请使用 --fresh")
    write_json(options_path, options)
    run_id = datetime.now(timezone(timedelta(hours=8))).strftime(f"{mode}-%Y%m%dT%H%M%S%f%z")
    report_path, pending_path = reports / f"{run_id}.json", reports / "pending-thumbnails.json"
    report = {"schema_version": 1, "kind": "collection_sync", "mode": mode, "method": method, "started_at": now(), "username": username,
              "scope": {"subject_types": list(types), "status": "done", "visibility": "public", "logs": False, "indices": False},
              "metadata_complete": False, "media_complete": False}
    try:
        if snapshot_loader is None:
            records, missing, counts, pages = read_collection_pages(username, types, work, fetcher, fresh)
        else:
            records, missing, counts, pages, extra = snapshot_loader(username, types, work, fetcher, fresh)
            report.update(extra)
        schema = bangumi.read_json(bangumi.SCHEMA_FILE)
        bangumi.check_schema_definition(schema)
        # Validate every row before publishing this full collection snapshot.
        for key, record in records.items():
            bangumi.validate_record(record, data / f"{key}.json", schema)
        pending, reused, before, fallback_covers = {}, 0, {}, {}
        # Keep unresolved entries outside this run's scope (new-only mode or
        # a restricted --types selection must not clear their failure list).
        saved_pending = bangumi.read_json(pending_path) if pending_path.is_file() else {}
        other_pending = {item["subject_id"]: item for item in saved_pending.get("items", [])
                         if item["subject_id"] not in records and (data / f"{item['subject_id']}.json").is_file()}
        for path in data.glob("*.json"):
            previous = bangumi.read_json(path)
            key = previous["subject_id"]
            if key in records:
                continue
            cover = previous["subject"]["cover"]
            if not cover["local_path"] or not (data / cover["local_path"]).is_file():
                other_pending.setdefault(key, pending_entry(previous, {"reason": "outside_current_sync_scope"}))
        for key, record in records.items():
            path = data / f"{key}.json"
            previous = None
            if path.exists():
                previous = bangumi.read_json(path)
                bangumi.require(previous["collection"]["username"] == username, path, "本地收藏账号不符")
                old_cover = previous["subject"]["cover"]
                if old_cover["local_path"]:
                    try:
                        bangumi.validate_record(previous, path, schema)
                        image_extension((data / old_cover["local_path"]).read_bytes())
                        fallback_covers[key] = deepcopy(old_cover)
                    except (ValueError, OSError):
                        pass
                if mode == "new":
                    # These keys were created by an unfinished new-only run.
                    # Resume their images without reverting local metadata
                    # edits (or a later update run) made since interruption.
                    incoming_cover = deepcopy(record["subject"]["cover"])
                    record = deepcopy(previous)
                    if key not in fallback_covers:
                        record["subject"]["cover"] = incoming_cover
                    records[key] = record
                if key in fallback_covers and old_cover["source_url"] == record["subject"]["cover"]["source_url"]:
                    record["subject"]["cover"]["local_path"] = old_cover["local_path"]
                    reused += 1
            before[key] = previous
            if record["subject"]["cover"]["local_path"] is None:
                pending[key] = pending_entry(record, missing.get(str(key), {"reason": "not_attempted"}))
            if previous != record:
                write_json(path, record)
        report.update(metadata_complete=True, counts=counts, pages=pages, record_count=len(records), **summarize_changes(before, records))
        write_json(report_path, report)

        def save_pending():
            combined = {**other_pending, **pending}
            write_json(pending_path, {"schema_version": 1, "username": username, "run_id": run_id,
                                     "updated_at": now(), "count": len(combined),
                                     "items": [combined[key] for key in sorted(combined)]})

        save_pending()
        downloaded = 0
        try:
            for position, (key, record) in enumerate(records.items(), 1):
                if key not in pending or not record["subject"]["cover"]["source_url"]:
                    continue
                try:
                    content = fetcher.get(record["subject"]["cover"]["source_url"], MAX_IMAGE_BYTES)
                    extension = image_extension(content)
                    relative = f"thumbnails/{key}{extension}"
                    target = data / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    temporary = target.with_name(target.name + ".part")
                    try:
                        temporary.write_bytes(content)
                        temporary.replace(target)
                    finally:
                        temporary.unlink(missing_ok=True)
                    record["subject"]["cover"]["local_path"] = relative
                    bangumi.validate_record(record, data / f"{key}.json", schema)
                    write_json(data / f"{key}.json", record)
                    old_cover = fallback_covers.get(key)
                    if old_cover and old_cover["local_path"] != relative:
                        (data / old_cover["local_path"]).unlink(missing_ok=True)
                    del pending[key]
                    downloaded += 1
                except (RuntimeError, ValueError, OSError) as error:
                    pending[key] = pending_entry(record, {"reason": "download_failed", "detail": str(error)})
                if position % 20 == 0:
                    save_pending()
                    print(f"缩略图进度 {position}/{len(records)}；已下载 {downloaded}，复用 {reused}，待处理 {len(pending)}", flush=True)
        finally:
            # A failed replacement must not strand a usable old image. Keep
            # its original URL/path pair; the new URL remains in pending.
            for key in pending.keys() & fallback_covers.keys():
                records[key]["subject"]["cover"] = fallback_covers[key]
                write_json(data / f"{key}.json", records[key])
            save_pending()
            report.update(downloaded_thumbnails=downloaded, reused_thumbnails=reused, pending_thumbnails=len(pending),
                          pending_thumbnails_total=len(other_pending) + len(pending), pending_file=pending_path.name,
                          **summarize_changes(before, records))
            write_json(report_path, report)
        if any(data.glob("*.json")):
            bangumi.read_records(data)
        artifacts = []
        for key, record in sorted(records.items()):
            file = data / f"{key}.json"
            artifact = {"subject_id": key, "json_sha256": hashlib.sha256(file.read_bytes()).hexdigest()}
            image = record["subject"]["cover"]["local_path"]
            if image:
                content = (data / image).read_bytes()
                artifact["thumbnail"] = {"path": image, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
            artifacts.append(artifact)
        report.update(finished_at=now(), media_complete=not pending, artifacts=artifacts)
        write_json(report_path, report)
        print(f"收藏元数据完成：{len(records)} 条；缩略图 {len(records) - len(pending)} 张，待补 {len(pending)} 张。", flush=True)
        print(f"本次新增 {report['added_records']} 条，更新 {report['changed_records']} 条，未变化 {report['unchanged_records']} 条；"
              f"跳过已有 key {report.get('skipped_existing_records', 0)} 条。", flush=True)
        for change in report["changes"]:
            description = "新增" if change["kind"] == "added" else "、".join(change["fields"])
            print(f"  {change['subject_id']}：{description}", flush=True)
        if other_pending:
            print(f"另有 {len(other_pending)} 张历史待补图片未在本次范围内；请运行 make bangumi-update。", flush=True)
        print(f"导入清单：{report_path}\n待补图片：{pending_path}", flush=True)
        return report
    except (RuntimeError, ValueError, OSError, KeyboardInterrupt) as error:
        report.update(stopped_at=now(), error="用户中断，可重新运行继续" if isinstance(error, KeyboardInterrupt) else str(error))
        write_json(report_path, report)
        raise


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--username", default="seiran")
    cli.add_argument("--types", nargs="+", choices=TYPES, default=list(TYPES))
    cli.add_argument("--data", type=Path, default=bangumi.ROOT / "data/bangumi")
    cli.add_argument("--work-dir", type=Path, default=bangumi.ROOT / ".work/bangumi-sync")
    cli.add_argument("--reports", type=Path, default=bangumi.ROOT / "data/imports/bangumi")
    cli.add_argument("--fresh", action="store_true", help="重新读取所有收藏分页；已有缩略图仍可复用")
    args = cli.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.username) or len(set(args.types)) != len(args.types):
        cli.error("用户名或条目类型不合法")
    try:
        synchronize(args.username, args.types, args.work_dir, args.data, args.reports, Fetcher(), args.fresh)
    except KeyboardInterrupt:
        cli.exit(130, "已停止；重新运行同一命令可继续。\n")
    except (RuntimeError, ValueError, OSError) as error:
        cli.exit(1, f"导入未完成：{error}\n已保存断点；请检查错误后重新运行。\n")


if __name__ == "__main__":
    main()
