"""Sync reference-only subjects, characters and persons without collection fields."""

import argparse
from copy import deepcopy
import re
from urllib.parse import urlsplit, urlunsplit

import bangumi
from bangumi_auth import ApiClient, ApiError, prompt_token, thumbnail_url
from bangumi_sync import Fetcher, MAX_IMAGE_BYTES, image_extension, now, write_json


SCHEMA_FILE = bangumi.ROOT / "schemas/bangumi/entity.schema.json"
KINDS = {"subject": "subjects", "character": "characters", "person": "persons"}
SUBJECT_TYPES = {1: "book", 2: "anime", 3: "music", 4: "game", 6: "real"}


def parse_key(value):
    """Typed keys avoid collisions with subjects and the other entity namespace."""
    match = re.fullmatch(r"(subject|character|person):([1-9][0-9]*)", value)
    if not match:
        try:
            parts = urlsplit(value)
        except ValueError:
            parts = None
        if (parts and parts.scheme == "https" and parts.netloc in {"bangumi.tv", "bgm.tv", "chii.in"}
                and not parts.query and not parts.fragment):
            match = re.fullmatch(r"/(subject|character|person)/([1-9][0-9]*)/?", parts.path)
    if not match or int(match[2]) >= 2**53:
        raise ValueError("资料 key 请写 subject:编号、character:编号、person:编号，或对应的 Bangumi HTTPS 链接")
    return match[1], int(match[2])


def entity_path(directory, kind, key):
    bangumi.require(kind in KINDS and type(key) is int and 0 < key < 2**53, "Bangumi 资料", "类型或 ID 无效")
    return directory / KINDS[kind] / f"{key}.json"


def image_url(value, kind="character"):
    if kind == "subject":
        return thumbnail_url({"images": {"common": value}})
    if not isinstance(value, str) or not value:
        return None
    parts = urlsplit("https:" + value if value.startswith("//") else value)
    if (parts.scheme not in {"http", "https"} or parts.netloc != "lain.bgm.tv"
            or "/pic/crt/" not in parts.path or "no_icon" in parts.path
            or parts.fragment or (parts.query and not re.fullmatch(r"r=\d+", parts.query))):
        return None
    return urlunsplit(("https", parts.netloc, parts.path, parts.query, ""))


def validate_entity(record, path):
    schema = bangumi.read_json(SCHEMA_FILE)
    bangumi.check_schema_definition(schema)
    bangumi.validate_schema(record, schema, str(path))
    kind, key = record["entity_type"], record["entity_id"]
    if kind == "subject":
        bangumi.require(record.get("subject_type") in SUBJECT_TYPES.values(), path, "缺少有效的作品类型")
    else:
        bangumi.require("subject_type" not in record, path, "角色／人物不能带作品类型")
    bangumi.require(path.name == f"{key}.json" and path.parent.name == KINDS[kind], path, "类型、文件夹或 ID 不符")
    bangumi.require(record["source"]["url"] == f"https://api.bgm.tv/v0/{KINDS[kind]}/{key}", path, "来源与类型／ID 不符")
    cover = record["cover"]
    if cover["source_url"] is not None:
        bangumi.require(image_url(cover["source_url"], kind) == cover["source_url"], path, "图片来源不是该类型的 Bangumi 图片")
    if cover["local_path"] is not None:
        pattern = rf"\.\./thumbnails/{kind}-{key}\.(jpg|jpeg|png|webp|gif|avif)"
        bangumi.require(re.fullmatch(pattern, cover["local_path"]), path, "缩略图路径与资料 key 不符")
        image = path.parent / cover["local_path"]
        database = path.parent.parent.resolve()
        bangumi.require(image.resolve().is_relative_to(database / "thumbnails"), path, "图片越过数据库边界")
        bangumi.require(image.is_file() and 0 < image.stat().st_size <= MAX_IMAGE_BYTES, path, "图片缺失、为空或超过 3 MB")


def read_entities(directory):
    records = []
    for kind, folder in KINDS.items():
        for path in sorted((directory / folder).glob("*.json")):
            record = bangumi.read_json(path)
            validate_entity(record, path)
            records.append(record)
    return sorted(records, key=lambda item: (item["entity_type"], item["entity_id"]))


def sync_entity(api, fetcher, directory, kind, key, index_id=None):
    path = entity_path(directory, kind, key)
    bangumi.require(index_id is None or (type(index_id) is int and 0 < index_id < 2**53), path, "目录 ID 无效")
    previous = bangumi.read_json(path) if path.is_file() else None
    if previous:
        validate_entity(previous, path)
    raw = api.get(f"/v0/{KINDS[kind]}/{key}")
    bangumi.require(type(raw.get("id")) is int and raw["id"] == key and isinstance(raw.get("name"), str) and raw["name"], path, "API ID 或名称无效")
    info, infobox = raw.get("summary"), raw.get("infobox") or []
    bangumi.require(isinstance(info, str) and isinstance(infobox, list) and all(isinstance(item, dict) for item in infobox), path, "API 简介或资料字段无效")
    if kind == "subject":
        bangumi.require(type(raw.get("type")) is int and raw["type"] in SUBJECT_TYPES, path, "API 作品类型无效")
        name_cn = raw.get("name_cn", "")
        bangumi.require(isinstance(name_cn, str), path, "API 作品中文名无效")
    else:
        name_cn = next((item["value"] for item in infobox if item.get("key") == "简体中文名" and isinstance(item.get("value"), str)), "")
    images = raw.get("images") or {}
    bangumi.require(isinstance(images, dict), path, "API 图片字段无效")
    sizes = ("common", "medium", "large", "small", "grid") if kind == "subject" else ("medium", "large", "small", "grid")
    remote = next((url for size in sizes if (url := image_url(images.get(size), kind))), None)
    record = {"schema_version": 1, "entity_type": kind, "entity_id": key,
              "name": raw["name"], "name_cn": name_cn, "info": info, "infobox": infobox,
              "cover": {"source_url": remote, "local_path": None},
              "source": {"method": "bangumi_api_v0", "url": f"https://api.bgm.tv/v0/{KINDS[kind]}/{key}",
                         "catalog_ids": sorted(set((previous or {}).get("source", {}).get("catalog_ids", []) + ([] if index_id is None else [index_id])))}}
    if kind == "subject":
        record["subject_type"] = SUBJECT_TYPES[raw["type"]]
    old_cover = previous["cover"] if previous and previous["cover"]["local_path"] else None
    pending = None
    if old_cover and old_cover["source_url"] == remote:
        image_extension((path.parent / old_cover["local_path"]).read_bytes())
        record["cover"] = deepcopy(old_cover)
    elif remote:
        try:
            bangumi.require(fetcher is not None, path, "需要图片下载器")
            content = fetcher.get(remote, MAX_IMAGE_BYTES)
            extension = image_extension(content)
            relative = f"../thumbnails/{kind}-{key}{extension}"
            target = path.parent / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + ".part")
            try:
                temporary.write_bytes(content)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
            record["cover"]["local_path"] = relative
        except (ValueError, RuntimeError, OSError) as error:
            pending = {"entity_type": kind, "entity_id": key, "source_url": remote, "reason": str(error)}
    else:
        pending = {"entity_type": kind, "entity_id": key, "source_url": None, "reason": "missing_source_url"}
    if pending and old_cover:
        record["cover"] = deepcopy(old_cover)
    validate_entity(record, path)
    write_json(path, record)
    print(f"{kind}:{key}：资料已保存，" + ("缩略图待补" if pending else "本地缩略图就绪"), flush=True)
    return record, pending


def add_entities(api, fetcher, root, keys, *, username="seiran", index_id=None):
    """An unavailable entity is a reported skip; account/authentication errors stop."""
    keys = list(dict.fromkeys(keys))
    bangumi.require(bool(keys), "资料同步", "至少提供一个资料 key")
    directory = root / "data/bangumi"
    for kind, key in keys:
        entity_path(directory, kind, key)
    bangumi.require(index_id is None or (type(index_id) is int and 0 < index_id < 2**53), "资料同步", "目录 ID 无效")
    identity = api.get("/v0/me")
    bangumi.require(identity.get("username") == username, "资料同步", f"Token 所属账号不是 {username}")
    report = {"schema_version": 1, "kind": "bangumi_entity_sync", "started_at": now(),
              "username": username, "catalog_id": index_id, "items": []}
    for kind, key in keys:
        item = {"entity_type": kind, "entity_id": key}
        try:
            _, pending = sync_entity(api, fetcher, directory, kind, key, index_id)
        except (ValueError, RuntimeError, OSError) as error:
            if isinstance(error, ApiError) and error.status == 401:
                raise
            item.update(status="unavailable", reason=str(error))
            print(f"提示：{kind}:{key} 未取得（{error}）；继续处理其他 key。", flush=True)
        else:
            item.update(status="saved", path=entity_path(directory, kind, key).relative_to(root).as_posix(),
                        pending_thumbnail=pending)
            reference = str(key) if kind == "subject" else f"{kind}:{key}"
            print(f"Markdown 引用：[[bangumi:{reference}]]", flush=True)
        report["items"].append(item)
    report["finished_at"] = now()
    report["saved_count"] = sum(item["status"] == "saved" for item in report["items"])
    report["unavailable_count"] = len(keys) - report["saved_count"]
    report["pending_thumbnail_count"] = sum(bool(item.get("pending_thumbnail")) for item in report["items"])
    report_path = root / "data/imports/bangumi/entities-latest.json"
    write_json(report_path, report)
    print(f"资料抓取结束：保存 {report['saved_count']} 项，未取得 {report['unavailable_count']} 项，缩略图待补 {report['pending_thumbnail_count']} 张。")
    print(f"本次清单：{report_path}\n将已保存的 key 引用与自己的评语写进 Markdown；此命令不修改文章。")
    return report


def main(argv=None, *, subjects_only=False):
    description = "按数字 ID 通过 API 下载 Bangumi 作品资料及缩略图" if subjects_only else "按 key 下载 Bangumi 作品／角色／人物资料及缩略图"
    cli = argparse.ArgumentParser(description=description + "，不创建收藏；使用个人 Token，不需要网页 Cookie")
    cli.add_argument("keys", nargs="+", metavar="ID" if subjects_only else "KEY",
                     help="作品数字 ID，例如 409344；可一次给多个" if subjects_only else "subject:作品编号、character:100656、person:编号或 Bangumi 链接；可一次给多个")
    cli.add_argument("--catalog", type=int, help="可选：记下来源目录 ID，不修改目录 Markdown")
    cli.add_argument("--username", default="seiran")
    args = cli.parse_args(argv)
    try:
        if subjects_only:
            bangumi.require(all(re.fullmatch(r"[1-9][0-9]*", value) for value in args.keys),
                            "作品同步", "请提供大于 0 的纯数字作品 ID，例如 npm run bangumi:add -- 409344")
        keys = [parse_key(f"subject:{value}" if subjects_only else value) for value in args.keys]
        bangumi.require(re.fullmatch(r"[A-Za-z0-9_-]+", args.username), "资料同步", "账号格式无效")
        bangumi.require(args.catalog is None or 0 < args.catalog < 2**53, "资料同步", "目录 ID 无效")
        add_entities(ApiClient(prompt_token()), Fetcher(), bangumi.ROOT, keys, username=args.username, index_id=args.catalog)
    except KeyboardInterrupt:
        cli.exit(130, "资料抓取已停止。\n")
    except (ValueError, RuntimeError, OSError) as error:
        cli.exit(1, f"资料抓取未启动或已停止：{error}\n不要发送 Token。\n")


if __name__ == "__main__":
    main()
