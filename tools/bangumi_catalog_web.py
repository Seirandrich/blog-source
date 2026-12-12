"""Read the non-subject entries missing from the public index API."""

from datetime import datetime, timedelta, timezone
import re
from urllib.parse import urlsplit

import bangumi
from bangumi_sync import Document


def require(value, message):
    bangumi.require(value, "目录网页", message)


def parse_catalog_html(text, metadata, subjects, username):
    tree = Document(text).root
    key = metadata["id"]
    column = tree.find(lambda n: n.attrs.get("id") == "columnSubjectBrowserA")
    require(column is not None, "未找到目录正文；可能需要登录，请提供已登录网页的 HTML")
    title = tree.find(lambda n: n.tag == "h1")
    require(title is not None and title.text().strip() == metadata["title"].strip(), "网页标题与 API 目录不符")
    header = column.find(lambda n: n.has_class("grp_box"))
    require(header is not None and header.find(lambda n: n.tag == "a" and urlsplit(n.attrs.get("href", "")).path == f"/user/{username}"), "网页目录作者不符")
    categories = column.find(lambda n: n.attrs.get("id") == "indexCatBox")
    all_link = categories.find(lambda n: n.tag == "a" and urlsplit(n.attrs.get("href", "")).path == f"/index/{key}" and not urlsplit(n.attrs.get("href", "")).query) if categories else None
    require(all_link is not None, "网页不是该目录的完整列表")
    total = re.fullmatch(r"\s*全部\s*(\d+)\s*", all_link.text())
    require(total and int(total[1]) == metadata["total"], "网页总数与 API 不符")
    updated = re.search(r"更新\s*(\d{4}-\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2})", header.text())
    require(updated is not None, "缺少网页目录更新时间")
    page_time = datetime.strptime(updated[1], "%Y-%m-%d %H:%M")
    api_time = datetime.fromisoformat(metadata["updated_at"].replace("Z", "+00:00"))
    require(api_time.tzinfo is not None and page_time == api_time.astimezone(timezone(timedelta(hours=8))).replace(second=0, microsecond=0, tzinfo=None), "网页与 API 更新时间不符，请重新保存网页")
    by_id = {row["id"]: row for row in subjects}
    rows, seen = [], set()
    for node in column.nodes():
        match = re.fullmatch(r"item_(?:(character|person))?([1-9]\d*)", node.attrs.get("id", ""))
        if not match:
            continue
        kind, entity_id = match[1] or "subject", int(match[2])
        require((kind, entity_id) not in seen, "网页条目重复")
        seen.add((kind, entity_id))
        heading = node.find(lambda n: n.tag == "h3")
        link = heading.find(lambda n: n.tag == "a" and urlsplit(n.attrs.get("href", "")).path == f"/{kind}/{entity_id}") if heading else None
        require(link is not None and link.text().strip(), "缺少条目名称或链接")
        if kind == "subject":
            require(entity_id in by_id, "网页作品清单与 API 不符，可能发生了目录修改")
            rows.append({**by_id[entity_id], "kind": kind})
        else:
            box = node.find(lambda n: n.has_class("comment-box"))
            comment = box.find(lambda n: n.has_class("text")) if box else None
            require(box is None or comment is not None, "角色／人物评语无法读取")
            rows.append({"kind": kind, "id": entity_id, "name": link.text().strip(),
                         "comment": comment.text().strip() if comment else ""})
    require({row["id"] for row in rows if row["kind"] == "subject"} == set(by_id), "网页漏掉了 API 中的作品")
    require(len(rows) == metadata["total"], "网页仍有缺项或分页，未导入残缺目录")
    return rows


def complete_catalog(metadata, subjects, root, username, fetcher=None):
    work = root / f".work/bangumi-catalog/{metadata['id']}"
    supplement = work / "supplement.json"
    if supplement.is_file():
        # One-time author-provided evidence, kept only in the temporary import
        # area. Successful import folds the prose into the article Markdown.
        source = bangumi.read_json(supplement)
        require(source.get("source") == "user_confirmed_screenshot" and source.get("index_id") == metadata["id"], "补录来源或目录 ID 不符")
        require(source.get("username") == username and source.get("title") == metadata["title"], "补录作者或标题不符")
        require(source.get("expected_total") == metadata["total"] and source.get("expected_subject_count") == len(subjects), "补录数量与当前目录不符")
        require(source.get("placement") == "after_subjects" and isinstance(source.get("items"), list), "补录顺序格式无效")
        rows = [{**row, "kind": "subject"} for row in subjects]
        seen = set()
        for item in source["items"]:
            kind, key = item.get("kind"), item.get("id")
            require(kind in {"character", "person"} and type(key) is int and 0 < key < 2**53 and (kind, key) not in seen, "补录类型或 ID 无效／重复")
            require(isinstance(item.get("name"), str) and item["name"] and isinstance(item.get("comment"), str), "补录名称或评语不完整")
            rows.append({field: item[field] for field in ("kind", "id", "name", "comment")})
            seen.add((kind, key))
        require(len(rows) == metadata["total"], "补录后数量仍不符")
        return rows, "user_confirmed_screenshot"
    saved = work / "page.html"
    if saved.is_file():
        require(saved.stat().st_size <= 5_000_000, "保存的网页超过大小上限")
        text, method = saved.read_text(encoding="utf-8"), "saved_catalog_html"
    elif fetcher:
        text, method = fetcher.get(f"https://bangumi.tv/index/{metadata['id']}", 5_000_000).decode("utf-8"), "public_catalog_html"
    else:
        return None, None
    return parse_catalog_html(text, metadata, subjects, username), method
