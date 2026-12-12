"""Validate the readable Bangumi store and export it offline (Python stdlib only)."""

import argparse
from contextlib import closing
from datetime import date
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import tempfile
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "schemas/bangumi/record.schema.json"
SQL_FILE = ROOT / "schemas/bangumi/sqlite.sql"
BANGUMI_HOSTS = {"bangumi.tv", "bgm.tv", "chii.in"}
SCHEMA_KEYWORDS = {
    "$schema", "title", "description", "type", "properties", "required",
    "additionalProperties", "const", "enum", "minimum", "maximum",
    "minLength", "pattern", "format", "items", "uniqueItems",
}
JSON_TYPES = {
    "object": dict, "array": list, "string": str, "integer": int,
    "boolean": bool, "null": type(None),
}


def require(condition, location, message):
    if not condition:
        raise ValueError(f"{location}: {message}")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "JSON", f"重复字段 {key!r}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def check_schema_definition(schema, location="schema"):
    """Support only the keywords used by our v1 schema; fail on unknown rules.

    This is not a general-purpose JSON Schema implementation. Keeping this small
    interpreter tied to the checked-in schema avoids a second set of field rules
    or a Python dependency solely for this sample.
    """
    require(isinstance(schema, dict), location, "只支持对象形式的 schema")
    require(not set(schema) - SCHEMA_KEYWORDS, location, "存在尚未实现的 schema 关键字")
    types = schema.get("type", [])
    types = types if isinstance(types, list) else [types]
    require(bool(types) and all(t in JSON_TYPES for t in types), location, "不支持的 type")
    require(schema.get("format") in {None, "date", "uri"}, location, "不支持的 format")
    for key, child in schema.get("properties", {}).items():
        check_schema_definition(child, f"{location}.{key}")
    if "items" in schema:
        check_schema_definition(schema["items"], f"{location}[]")


def validate_schema(value, schema, location):
    types = schema["type"]
    types = types if isinstance(types, list) else [types]
    require(any(type(value) is JSON_TYPES[t] for t in types), location, f"类型必须为 {types}")
    if "const" in schema:
        require(value == schema["const"], location, f"必须为 {schema['const']!r}")
    if "enum" in schema:
        require(value in schema["enum"], location, f"必须属于 {schema['enum']}")
    if isinstance(value, dict):
        require(not set(schema.get("required", [])) - set(value), location, "缺少必填字段")
        fields = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            require(not set(value) - set(fields), location, "含未知字段，请先升级格式与导出工具")
        for key, child in value.items():
            if key in fields:
                validate_schema(child, fields[key], f"{location}.{key}")
    elif isinstance(value, list):
        if schema.get("uniqueItems"):
            encoded = [json.dumps(v, ensure_ascii=False, sort_keys=True) for v in value]
            require(len(set(encoded)) == len(encoded), location, "数组含重复项")
        for position, child in enumerate(value):
            validate_schema(child, schema["items"], f"{location}[{position}]")
    elif isinstance(value, str):
        require(len(value) >= schema.get("minLength", 0), location, "字符串过短")
        if "pattern" in schema:
            require(re.search(schema["pattern"], value) is not None, location, "字符串格式错误")
        if schema.get("format") == "date":
            try:
                date.fromisoformat(value)
            except ValueError:
                raise ValueError(f"{location}: 无效日期 {value!r}") from None
        if schema.get("format") == "uri":
            parts = urlsplit(value)
            require(bool(parts.scheme), location, "需要绝对 URL")
    elif type(value) is int:
        if "minimum" in schema:
            require(value >= schema["minimum"], location, "数值低于下限")
        if "maximum" in schema:
            require(value <= schema["maximum"], location, "数值高于上限")


def web_url(value, location, hosts=None):
    parts = urlsplit(value)
    require(parts.scheme == "https" and bool(parts.hostname), location, "需要 HTTPS 网页地址")
    require(parts.username is None and parts.password is None, location, "URL 不得包含凭证")
    if hosts:
        require(parts.hostname in hosts, location, "来源必须为 Bangumi")
    return parts


def validate_record(record, path, schema):
    validate_schema(record, schema, str(path))
    subject_id = record["subject_id"]
    require(path.name == f"{subject_id}.json", path, "文件名与 subject_id 不符")
    subject, collection, source = (record[k] for k in ("subject", "collection", "source"))
    subject_url = web_url(subject["url"], f"{path}: subject.url", BANGUMI_HOSTS)
    require(subject_url.path == f"/subject/{subject_id}", path, "作品链接与 key 不符")
    source_url = web_url(source["url"], f"{path}: source.url", BANGUMI_HOSTS)
    expected = f"/{subject['type']}/list/{collection['username']}/collect"
    require(source_url.path.rstrip("/") == expected, path, "来源不是该用户该类型的已完成收藏页")
    require(source_url.fragment in {"", f"item_{subject_id}"}, path, "来源锚点与 key 不符")
    try:
        raw_date = date(*map(int, collection["date_raw"].split("-")))
    except ValueError:
        raise ValueError(f"{path}: collection.date_raw 无效") from None
    require(raw_date.isoformat() == collection["date"], path, "网页日期原文与标准日期不符")
    cover = subject["cover"]
    if cover["source_url"] is not None:
        web_url(cover["source_url"], f"{path}: cover.source_url")
    if cover["local_path"] is not None:
        relative = PurePosixPath(cover["local_path"])
        require(len(relative.parts) == 2 and relative.parts[0] == "thumbnails", path, "缩略图必须位于 thumbnails 子目录")
        require(relative.stem == str(subject_id), path, "缩略图文件名与 subject_id 不符")
        require(relative.suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}, path, "不支持的缩略图扩展名")
        local_file = path.parent / relative
        require(local_file.resolve().is_relative_to((path.parent / "thumbnails").resolve()), path, "缩略图不能指向 thumbnails 目录外")
        require(local_file.resolve().is_relative_to(path.parent.resolve()), path, "缩略图不能指向数据库目录外")
        require(local_file.is_file(), path, "本地封面不存在")
        require(0 < local_file.stat().st_size <= 3_000_000, path, "封面为空或超过 3 MB")


def read_records(directory):
    schema = read_json(SCHEMA_FILE)
    check_schema_definition(schema)
    require(not list(directory.glob("*/record.json")), directory, "仍有旧目录格式，请迁移为 <subject_id>.json")
    paths = sorted(directory.glob("*.json"))
    require(bool(paths), directory, "没有收藏记录")
    records, seen, owners = [], set(), set()
    for path in paths:
        record = read_json(path)
        validate_record(record, path, schema)
        subject_id = record["subject_id"]
        require(subject_id not in seen, path, "作品 key 重复")
        seen.add(subject_id)
        owners.add(record["collection"]["username"])
        records.append(record)
    require(len(owners) == 1, directory, "收藏库不能混入多个用户")
    return sorted(records, key=lambda r: r["subject_id"])


def create_database(connection, records, entities=()):
    connection.executescript(SQL_FILE.read_text(encoding="utf-8"))
    with connection:
        for record in records:
            key = record["subject_id"]
            subject, collection, source = (record[k] for k in ("subject", "collection", "source"))
            connection.execute(
                "INSERT INTO subjects VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (key, record["schema_version"], subject["name"], subject["name_cn"], subject["type"],
                 subject["info"], subject["url"], subject["cover"]["source_url"], subject["cover"]["local_path"]),
            )
            connection.execute(
                "INSERT INTO collections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (key, collection["username"], collection["status"], collection["rating"], collection["comment"],
                 collection["date"], collection["date_raw"], collection["date_precision"],
                 int(collection["private"]), source["method"], source["url"]),
            )
            connection.executemany("INSERT INTO collection_tags VALUES (?, ?, ?)",
                                   [(key, position, tag) for position, tag in enumerate(collection["tags"])])
        for record in entities:
            connection.execute("INSERT INTO catalog_entities VALUES (?, ?, ?)",
                               (record["entity_type"], record["entity_id"], json.dumps(record, ensure_ascii=False)))


def restore_records(connection):
    """Reconstruct every field to verify export losslessness, including tag order."""
    connection.row_factory = sqlite3.Row
    records = []
    for subject in connection.execute("SELECT * FROM subjects ORDER BY subject_id").fetchall():
        key = subject["subject_id"]
        collection = connection.execute("SELECT * FROM collections WHERE subject_id = ?", (key,)).fetchone()
        tags = connection.execute("SELECT tag FROM collection_tags WHERE subject_id = ? ORDER BY position", (key,))
        records.append({
            "schema_version": subject["schema_version"],
            "subject_id": key,
            "subject": {
                "name": subject["name"], "name_cn": subject["name_cn"], "type": subject["type"],
                "info": subject["info"], "url": subject["url"],
                "cover": {"source_url": subject["cover_source_url"], "local_path": subject["cover_local_path"]},
            },
            "collection": {
                "username": collection["username"], "status": collection["status"],
                "rating": collection["rating"], "tags": [t["tag"] for t in tags],
                "comment": collection["comment"], "date": collection["date"],
                "date_raw": collection["date_raw"], "date_precision": collection["date_precision"],
                "private": bool(collection["private"]),
            },
            "source": {"method": collection["source_method"], "url": collection["source_url"]},
        })
    return records


def restore_entities(connection):
    return [json.loads(row[0]) for row in connection.execute("SELECT record_json FROM catalog_entities ORDER BY entity_type, entity_id")]


def check_database(connection, records, entities=()):
    require(connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite", "完整性检查失败")
    require(not connection.execute("PRAGMA foreign_key_check").fetchall(), "SQLite", "关联检查失败")
    require(restore_records(connection) == records, "SQLite", "导出后字段与 JSON 不一致")
    require(restore_entities(connection) == sorted(entities, key=lambda r: (r["entity_type"], r["entity_id"])), "SQLite", "引用资料导出后与 JSON 不一致")


def sql_value(value):
    if value is None:
        return "NULL"
    if type(value) is int:
        return str(value)
    require(isinstance(value, str), "SQL", "不支持的字段类型")
    # Literal CR/LF inside SQL strings would be changed by universal-newline
    # readers or platform line-ending conversion. SQLite quote() also truncates
    # text containing NUL. Keep these UTF-8 bytes inside a TEXT expression.
    if any(character in value for character in "\r\n\0"):
        return "CAST(X'" + value.encode("utf-8").hex() + "' AS TEXT)"
    return "'" + value.replace("'", "''") + "'"


def dump_database(connection):
    statements = ["-- SQLite-compatible export; JSON remains authoritative.",
                  SQL_FILE.read_text(encoding="utf-8").strip(), "BEGIN TRANSACTION;"]
    # Fixed v1 tables, in foreign-key order. Identifiers never come from data.
    for table, ordering in (("subjects", "subject_id"), ("collections", "subject_id"),
                            ("collection_tags", "subject_id, position"), ("catalog_entities", "entity_type, entity_id")):
        for row in connection.execute(f'SELECT * FROM "{table}" ORDER BY {ordering}'):
            statements.append(f'INSERT INTO "{table}" VALUES (' + ",".join(sql_value(value) for value in row) + ");")
    statements.append("COMMIT;")
    return "\n".join(statements) + "\n"


def export_database(records, output, entities=()):
    # Validate both forms before replacing any existing export. No JSON is modified.
    with closing(sqlite3.connect(":memory:")) as connection:
        create_database(connection, records, entities)
        check_database(connection, records, entities)
        sql = dump_database(connection)
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="bangumi-export-", dir=output) as temporary:
            temporary = Path(temporary)
            database_file = temporary / "bangumi.sqlite"
            with closing(sqlite3.connect(database_file)) as disk:
                connection.backup(disk)
                check_database(disk, records, entities)
            sql_file = temporary / "bangumi.sql"
            sql_file.write_text(sql, encoding="utf-8", newline="\n")
            # Validate the saved file through an ordinary text reader, not just
            # an in-memory string, before replacing either previous export.
            with closing(sqlite3.connect(":memory:")) as restored:
                restored.executescript(sql_file.read_text(encoding="utf-8"))
                check_database(restored, records, entities)
            os.replace(database_file, output / "bangumi.sqlite")
            os.replace(sql_file, output / "bangumi.sql")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["check", "export"])
    cli.add_argument("--data", type=Path, default=ROOT / "data/bangumi")
    cli.add_argument("--output-dir", type=Path, help="仅在明确需要导出时指定输出目录；日常同步不生成 SQL／SQLite")
    args = cli.parse_args()
    if args.command == "export" and args.output_dir is None:
        cli.error("导出需要显式指定 --output-dir；日常收藏库仅保留 JSON 与缩略图")
    try:
        from bangumi_entities import read_entities
        records = read_records(args.data)
        entities = read_entities(args.data)
        rated = sum(record["collection"]["rating"] is not None for record in records)
        commented = sum(bool(record["collection"]["comment"]) for record in records)
        print(f"收藏库检查通过：{len(records)} 条，{rated} 条有评分，{commented} 条有短评。")
        reference_subjects = sum(item["entity_type"] == "subject" for item in entities)
        print(f"引用资料检查通过：{reference_subjects} 部作品资料，{len(entities) - reference_subjects} 个角色／人物；不计入作品收藏数。")
        if args.command == "export":
            export_database(records, args.output_dir, entities)
            print(f"已生成 {args.output_dir / 'bangumi.sqlite'} 和 {args.output_dir / 'bangumi.sql'}")
            print("两种导出均已还原核对，所有字段及标签顺序与 JSON 一致。")
    except (ValueError, OSError, sqlite3.Error) as error:
        cli.exit(1, f"Bangumi 数据错误：{error}\n")


if __name__ == "__main__":
    main()
