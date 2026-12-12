"""Create local Markdown catalogs or import a Bangumi index as an editable draft.

Only this explicit import command accesses Bangumi. Catalog prose lives in
Markdown. Referenced characters/persons and their thumbnails are synced;
existing subject collections and their thumbnails are not modified.
"""

import argparse
from datetime import datetime, timedelta, timezone
import difflib
import hashlib
import html
import json
from pathlib import Path
import re

import bangumi
from bangumi_auth import ApiClient, ApiError, prompt_token
from bangumi_sync import Fetcher, now, write_json
from bangumi_catalog_web import complete_catalog
from bangumi_entities import entity_path, sync_entity, validate_entity


BEIJING = timezone(timedelta(hours=8))
LIMIT = 50
SUBJECT_TYPES = {1, 2, 3, 4, 6}


class CatalogIncomplete(ValueError):
    """A complete API response may still omit non-subject catalog entries."""

    def __init__(self, metadata, records):
        self.metadata, self.records = metadata, records
        super().__init__(f"目录 {metadata['id']} 总数 {metadata['total']} 与作品接口返回 {len(records)} 不一致；"
                         "另有项目未从作品接口取得")


def require(value, message):
    if not value:
        raise ValueError(message)


def timestamp(value):
    require(isinstance(value, str), "目录时间不是字符串")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(parsed.tzinfo is not None, "目录时间缺少时区")
        return parsed.astimezone(BEIJING).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        raise ValueError("目录时间无效或缺少时区") from None


def literal_markdown(value):
    """Keep source text as text; handle common emphasis, leave unknown BBCode visible."""
    value = html.escape(value, quote=False).replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"([\\`*_{}\[\]#!|])", r"\\\1", value)
    value = re.sub(r"(?m)^(\s*)([-+=~])", r"\1\\\2", value)
    value = re.sub(r"(?m)^(\s*\d+)([.)])(?=\s)", r"\1\\\2", value)
    for tag, marker in [("b", "**"), ("i", "*"), ("s", "~~")]:
        value = re.sub(r"\\\[" + tag + r"\\\]([\s\S]*?)\\\[/" + tag + r"\\\]",
                       lambda match: marker + match[1] + marker, value, flags=re.I)
    return value


def read_index(api, key, username):
    identity = api.get("/v0/me")
    require(identity.get("username") == username, f"Token 所属账号不是 {username}")
    metadata = api.get(f"/v0/indices/{key}")
    require(metadata.get("id") == key, "目录 ID 与请求不符")
    require(metadata.get("creator", {}).get("username") == username, "目录创建者与当前账号不符")
    require(isinstance(metadata.get("title"), str) and metadata["title"].strip() and "\n" not in metadata["title"], "缺少有效目录标题")
    require(isinstance(metadata.get("desc"), str), "缺少目录简介")
    timestamp(metadata.get("created_at"))
    timestamp(metadata.get("updated_at"))
    require(type(metadata.get("total")) is int and metadata["total"] >= 0, "目录总数无效")
    records, seen, offset, expected, first = [], set(), 0, None, None
    while expected is None or offset < expected:
        page = api.get(f"/v0/indices/{key}/subjects?limit={LIMIT}&offset={offset}")
        total, rows = page.get("total"), page.get("data")
        require(type(total) is int and total >= 0 and isinstance(rows, list), "目录分页总数或列表无效")
        require(page.get("offset") == offset and page.get("limit") == LIMIT, "目录分页偏移或大小不符")
        require(len(rows) <= LIMIT and offset + len(rows) <= total and (rows or offset == total == 0), "目录返回不完整的分页")
        if expected is None:
            expected, first = total, page
        require(total == expected, "目录总数在抓取期间发生变化，请重试")
        for row in rows:
            key_id = row.get("id")
            require(type(key_id) is int and key_id > 0 and key_id not in seen, "目录作品 ID 无效或重复")
            require(type(row.get("type")) is int and row["type"] in SUBJECT_TYPES, "目录包含当前作品接口无法解释的项目类型")
            require(isinstance(row.get("name"), str) and row["name"] and isinstance(row.get("comment"), str), "目录作品名称或评语缺失")
            seen.add(key_id)
            # `kind` is our namespace discriminator, never supplied by this API.
            records.append({field: value for field, value in row.items() if field != "kind"})
        offset += len(rows)
        print(f"目录条目：{offset}/{expected}", flush=True)
    latest = api.get(f"/v0/indices/{key}")
    require(all(latest.get(field) == metadata.get(field) for field in ["id", "title", "desc", "total", "updated_at"]), "目录在抓取期间变化，请重新导入")
    latest_page = api.get(f"/v0/indices/{key}/subjects?limit={LIMIT}&offset=0")
    signature = lambda page: (page.get("total"), [(row.get("id"), row.get("comment"), row.get("sort")) for row in page.get("data", [])])
    require(signature(latest_page) == signature(first), "目录顺序或评语在抓取期间变化，请重新导入")
    require(metadata["total"] >= len(records), "目录总数小于作品清单，API 数据不一致")
    if metadata["total"] != len(records):
        raise CatalogIncomplete(metadata, records)
    return metadata, records


def header(title, slug, date, *, source=None, keys=()):
    quote = lambda value: json.dumps(value, ensure_ascii=False)
    tags = ["杂谈"] if source else []
    lines = ["---", f"id: {quote(slug)}", f"title: {quote(title)}", f"slug: {quote(slug)}",
             f"date: {date}", "format: catalog", "draft: true", f"tags: {quote(tags)}", f"bgm: {json.dumps(list(keys))}"]
    if source:
        lines += ["source:", '  kind: "bangumi-index"', f"  id: {source['id']}",
                  f"  url: {quote('https://bangumi.tv/index/' + str(source['id']))}",
                  f"  updated_at: {quote(timestamp(source['updated_at']))}"]
    return "\n".join(lines + ["---", "", "# " + literal_markdown(title), ""])


def render_index(metadata, rows, directory, *, unreturned=0):
    keys, missing, blocks = [], [], []
    schema = bangumi.read_json(bangumi.SCHEMA_FILE)
    for row in rows:  # Preserve API pagination order, never regroup by type or score.
        key = row["id"]
        kind = row.get("kind", "subject")
        if kind in {"character", "person"}:
            local = entity_path(directory, kind, key)
            if local.is_file():
                validate_entity(bangumi.read_json(local), local)
                keys.append(f"{kind}:{key}")
                blocks.append(f"[[bangumi:{kind}:{key}]]")
            else:
                # Keep known names/comments even when the profile cannot be fetched.
                blocks.append(f"### [{literal_markdown(row['name'])}](https://bangumi.tv/{kind}/{key})")
            if row["comment"]:
                blocks.append(literal_markdown(row["comment"]))
            continue
        local = directory / f"{key}.json"
        if local.is_file():
            record = bangumi.read_json(local)
            bangumi.validate_record(record, local, schema)
            require(record["collection"]["username"] == metadata["creator"]["username"], "本地收藏账号不符")
            keys.append(key)
            blocks.append(f"[[bangumi:{key}]]")
        else:
            # Reference-only subjects do not invent a completed collection.
            missing.append(key)
            reference = entity_path(directory, "subject", key)
            if reference.is_file():
                validate_entity(bangumi.read_json(reference), reference)
                keys.append(key)
                blocks.append(f"[[bangumi:{key}]]")
            else:
                blocks.append(f"### [{literal_markdown(row['name'])}](https://bangumi.tv/subject/{key})")
        if row["comment"]:
            blocks.append(literal_markdown(row["comment"]))
    slug = f"bangumi-index-{metadata['id']}"
    content = header(metadata["title"], slug, timestamp(metadata["created_at"]), source=metadata, keys=keys)
    if metadata["desc"]:
        content += "\n" + literal_markdown(metadata["desc"]) + "\n"
    if unreturned:
        content += (f"\n<!-- Bangumi 导入待补：本次取得 {len(rows)}/{metadata['total']} 项，另有 {unreturned} 项未取得。"
                    "请核对原目录并手动补入；人物 key 下载与引用写法见 docs/bangumi-catalogs.md。 -->\n")
    return content + "\n" + "\n\n".join(blocks) + "\n", missing


def save_markdown(content, destination, work):
    if destination.exists():
        original = destination.read_text(encoding="utf-8")
        if original == content:
            return "unchanged"
        work.mkdir(parents=True, exist_ok=True)
        (work / "index.md").write_text(content, encoding="utf-8", newline="\n")
        diff = difflib.unified_diff(original.splitlines(True), content.splitlines(True), fromfile=str(destination), tofile=str(work / "index.md"))
        (work / "changes.diff").write_text("".join(diff), encoding="utf-8", newline="\n")
        return "candidate"
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation: never overwrite an article another process just wrote.
    with destination.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)
    return "created"


def import_index(api, key, root, username="seiran", *, fetcher=None):
    work = root / f".work/bangumi-catalog/{key}"
    extra_source = None
    try:
        metadata, rows = read_index(api, key, username)
    except CatalogIncomplete as error:
        # Save only an explicit set of fields: never serialize the API client,
        # credentials, arbitrary response fields or a second permanent body.
        report = {"schema_version": 1, "kind": "bangumi_index_incomplete",
                  "index_id": key, "source_url": f"https://bangumi.tv/index/{key}",
                  "checked_at": now(), "reason": "count_mismatch",
                  "metadata_total": error.metadata["total"], "subject_total": len(error.records),
                  "subjects": [{field: row[field] for field in ("id", "type", "name")} for row in error.records]}
        diagnostic = work / "diagnostic.json"
        write_json(diagnostic, report)
        print(f"缺项报告（含已取得作品名与 ID）：{diagnostic}", flush=True)
        try:
            rows, extra_source = complete_catalog(error.metadata, error.records, root, username, fetcher)
        except (ValueError, RuntimeError, OSError) as detail:
            print(f"提示：网页补齐暂不可用（{detail}）；继续保存 API 已取得的作品和评语。", flush=True)
            rows, extra_source = None, None
        if rows is None:
            rows = error.records
        metadata = error.metadata
    unreturned = metadata["total"] - len(rows)
    if unreturned:
        print(f"提示：目录 {key} 还有 {unreturned} 项未取得；仍生成草稿，可用 npm run bangumi:entity 下载人物 key 后手动补入。", flush=True)
    entity_pending, entity_unavailable = [], []
    for row in rows:
        kind = row.get("kind", "subject")
        if kind in {"character", "person"} or not (root / f"data/bangumi/{row['id']}.json").is_file():
            try:
                _, pending = sync_entity(api, fetcher, root / "data/bangumi", kind, row["id"], key)
            except (ValueError, RuntimeError, OSError) as error:
                if isinstance(error, ApiError) and error.status == 401:
                    raise
                entity_unavailable.append({"entity_type": kind, "entity_id": row["id"], "reason": str(error)})
                print(f"提示：{kind}:{row['id']} 资料未取得；保留已有卡片或原站链接以及目录评语。", flush=True)
            else:
                if pending:
                    entity_pending.append(pending)
    content, missing = render_index(metadata, rows, root / "data/bangumi", unreturned=unreturned)
    target = root / f"content/posts/bangumi-index-{key}/index.md"
    status = save_markdown(content, target, work)
    report = {"schema_version": 1, "kind": "bangumi_index_markdown", "index_id": key,
              "source_url": f"https://bangumi.tv/index/{key}", "imported_at": now(), "status": status,
              "source_total": metadata["total"], "record_count": len(rows),
              "content_complete": unreturned == 0, "unreturned_item_count": unreturned,
              "ordered_subject_ids": [row["id"] for row in rows if row.get("kind", "subject") == "subject"],
              "ordered_items": [{"kind": row.get("kind", "subject"), "id": row["id"]} for row in rows],
              "extra_entries_source": extra_source, "pending_entities": entity_unavailable,
              "pending_entity_thumbnails": entity_pending,
              "uncollected_subject_ids": missing, "source_updated_at": metadata["updated_at"],
              "candidate_sha256": hashlib.sha256(content.encode()).hexdigest(),
              "destination": target.relative_to(root).as_posix()}
    write_json(root / f"data/imports/bangumi/catalog-{key}.json", report)
    if status == "created" and extra_source == "user_confirmed_screenshot":
        (work / "supplement.json").unlink()
    if not unreturned:
        (work / "diagnostic.json").unlink(missing_ok=True)
    print(f"目录 {key}：{len(rows)} 项，{status}。")
    if missing:
        print("以下 key 没有本地已完成收藏记录；已下载的作品资料用于卡片，不添加收藏状态：" + ", ".join(map(str, missing)))
    if entity_pending:
        print(f"引用资料缩略图待补 {len(entity_pending)} 张，详情在导入清单；可重新导入单篇重试。")
    if status == "candidate":
        print(f"已有 Markdown 保持原样。候选文件：{work / 'index.md'}\n差异：{work / 'changes.diff'}")
    else:
        print(f"Markdown：{target}\n首次导入为草稿；检查后将 draft 改为 false 即可发布。")
    return status


def read_annual_plan(root):
    plan = bangumi.read_json(root / "config/bangumi-annual-catalogs.json")
    require(isinstance(plan, dict), "年度目录配置必须是 JSON 对象")
    username = plan.get("username")
    require(isinstance(username, str) and re.fullmatch(r"[A-Za-z0-9_-]+", username), "年度目录账号无效")
    rows = plan.get("catalogs")
    require(isinstance(rows, list) and rows, "年度目录清单不能为空")
    years, keys = set(), set()
    for row in rows:
        require(isinstance(row, dict), "年度目录清单格式无效")
        year, key = row.get("year"), row.get("index_id")
        require(type(year) is int and 1900 <= year <= 9999 and year not in years, "年度目录年份无效或重复")
        require(type(key) is int and 0 < key < 2**53 and key not in keys, "年度目录 ID 无效或重复")
        years.add(year)
        keys.add(key)
    return plan


def import_annual(root, api_factory, *, fetcher=None):
    """Import only the explicit selection. Resume by keeping existing articles."""
    plan = read_annual_plan(root)
    api, created, kept = None, [], []
    for row in plan["catalogs"]:
        key, year = row["index_id"], row["year"]
        target = root / f"content/posts/bangumi-index-{key}/index.md"
        if target.is_file():
            print(f"{year} 年度目录 {key}：已有 Markdown，保留。", flush=True)
            kept.append(key)
            continue
        if api is None:
            api = api_factory()  # One Token prompt for the whole batch, none when complete.
        print(f"正在导入 {year} 年度目录 {key}…", flush=True)
        status = import_index(api, key, root, plan["username"], **({"fetcher": fetcher} if fetcher else {}))
        require(status != "candidate", f"目录 {key} 在导入期间已有本地文章；请检查候选差异")
        created.append(key)
    print(f"选定年度目录草稿处理完成：新增 {len(created)} 篇，保留已有 {len(kept)} 篇；没有遍历其他目录。")
    print("如有未取得项，按导入提示手动补写；用 make preview 检查后，将需要发布文章的 draft 改为 false。")
    return {"created": created, "kept": kept}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="离线新建可编辑的 Markdown 目录草稿")
    new.add_argument("title")
    new.add_argument("--slug")
    migrate = commands.add_parser("import", help="用个人 Token 将 Bangumi 目录导入为 Markdown")
    migrate.add_argument("index_id", type=int)
    migrate.add_argument("--username", default="seiran")
    commands.add_parser("annual", help="只补入配置中选定的年度目录；已有文章保留，一次输入 Token")
    args = cli.parse_args()
    try:
        if args.command == "new":
            require(args.title.strip() and "\n" not in args.title and "\r" not in args.title, "标题不能为空或包含换行")
            slug = args.slug or datetime.now(BEIJING).strftime("catalog-%Y%m%d-%H%M%S-%f")
            require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", slug), "slug 仅使用英文、数字、下划线或连字符")
            target = bangumi.ROOT / f"content/posts/{slug}/index.md"
            require(not target.exists(), f"文件已存在：{target}")
            deleted = bangumi.ROOT / "config/deleted-posts.json"
            require(not deleted.exists() or slug not in bangumi.read_json(deleted), "该 slug 属于主动删除文章，请另选")
            content = header(args.title.strip(), slug, now()) + "\n这里写目录简介。\n\n<!-- 另起一行写 [[bangumi:作品ID]]；空一行后写这份目录的评语。 -->\n"
            save_markdown(content, target, bangumi.ROOT / ".work/bangumi-catalog")
            print(f"已创建草稿：{target}\n用 Typora 编辑；预览确认后将 draft 改为 false。")
        elif args.command == "annual":
            import_annual(bangumi.ROOT, lambda: ApiClient(prompt_token()), fetcher=Fetcher())
        else:
            require(args.index_id > 0 and re.fullmatch(r"[A-Za-z0-9_-]+", args.username), "目录 ID 或账号无效")
            status = import_index(ApiClient(prompt_token()), args.index_id, bangumi.ROOT, args.username, fetcher=Fetcher())
            if status == "candidate":
                cli.exit(2, "源目录与已有文章不同；请查看候选差异，原文章未覆盖。\n")
    except KeyboardInterrupt:
        cli.exit(130, "目录导入已停止。\n")
    except (ValueError, RuntimeError, OSError) as error:
        cli.exit(1, f"目录操作未完成：{error}\n不要发送 Token；本次失败前已保存的草稿仍保留。\n")


if __name__ == "__main__":
    main()
